from flask import Flask, render_template, request, redirect, session
import pymysql
import bcrypt
import os
import uuid

from werkzeug.utils import secure_filename

# Local config is optional.
# Render will use environment variables instead.
try:
    import config
except ImportError:
    config = None


app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "abilityhire_local_secret"
)


# =====================================
# DATABASE CONNECTION
# =====================================

def get_connection():

    db_host = os.environ.get("DB_HOST") or (
        config.DB_HOST if config else None
    )

    db_user = os.environ.get("DB_USER") or (
        config.DB_USER if config else None
    )

    db_password = os.environ.get("DB_PASSWORD") or (
        config.DB_PASSWORD if config else None
    )

    db_name = os.environ.get("DB_NAME") or (
        config.DB_NAME if config else None
    )

    db_port = int(os.environ.get("DB_PORT", 3306))

    if not all([db_host, db_user, db_password, db_name]):
        raise RuntimeError(
            "Database configuration is missing. "
            "Check your environment variables or config.py."
        )

    connection_settings = {
        "host": db_host,
        "user": db_user,
        "password": db_password,
        "database": db_name,
        "port": db_port,
        "cursorclass": pymysql.cursors.DictCursor
    }

    # TiDB Cloud TLS connection
    if os.environ.get("DB_HOST"):

        ca_path = os.environ.get(
            "DB_SSL_CA",
            "certs/tidb-ca.pem"
        )

        if not os.path.isabs(ca_path):
            ca_path = os.path.join(app.root_path, ca_path)

        connection_settings["ssl"] = {
            "ca": ca_path
        }

    return pymysql.connect(**connection_settings)


# =====================================
# HEALTH CHECK
# =====================================

@app.route("/healthz")
def healthz():
    return "OK", 200


# =====================================
# RESUME SETTINGS
# =====================================

UPLOAD_FOLDER = os.path.join(
    app.root_path,
    "static",
    "resumes"
)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

ALLOWED_EXTENSIONS = {"pdf", "doc", "docx"}


def allowed_file(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


# =====================================
# HOME
# =====================================

@app.route("/")
def index():

    return render_template("index.html")


# =====================================
# REGISTER
# =====================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        full_name = request.form.get("full_name")
        email = request.form.get("email")
        password = request.form.get("password")
        phone = request.form.get("phone")
        role = request.form.get("role")

        if not all([full_name, email, password, role]):
            return "Please fill all required fields."

        if role not in ["candidate", "employer"]:
            return "Invalid user role."

        hashed_password = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        connection = get_connection()

        try:

            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    INSERT INTO users
                    (full_name, email, password, phone, role)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        full_name,
                        email,
                        hashed_password,
                        phone,
                        role
                    )
                )

            connection.commit()

            return redirect("/login")

        except pymysql.err.IntegrityError:

            connection.rollback()

            return "Email already registered."

        finally:

            connection.close()

    return render_template("register.html")


# =====================================
# LOGIN
# =====================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email")
        password = request.form.get("password")

        if not email or not password:
            return "Please enter email and password."

        connection = get_connection()

        try:

            with connection.cursor() as cursor:

                cursor.execute(
                    "SELECT * FROM users WHERE email = %s",
                    (email,)
                )

                user = cursor.fetchone()

            if user and bcrypt.checkpw(
                password.encode("utf-8"),
                user["password"].encode("utf-8")
            ):

                session.clear()

                session["user"] = user["full_name"]
                session["user_id"] = user["id"]
                session["email"] = user["email"]
                session["role"] = user["role"]

                return redirect("/dashboard")

            return "Invalid Email or Password."

        finally:

            connection.close()

    return render_template("login.html")


# =====================================
# DASHBOARD
# =====================================

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect("/login")

    role = session.get("role")
    name = session.get("user")

    if role == "candidate":

        return render_template(
            "candidate_dashboard.html",
            name=name
        )

    elif role == "employer":

        return render_template(
            "employer_dashboard.html",
            name=name
        )

    return redirect("/login")


# =====================================
# EXPLORE JOBS
# =====================================

@app.route("/jobs")
def jobs():

    connection = get_connection()

    try:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    jobs.job_id,
                    jobs.job_title,
                    jobs.job_description,
                    jobs.location,
                    jobs.salary,
                    jobs.job_type,
                    companies.company_name
                FROM jobs
                INNER JOIN companies
                ON jobs.company_id = companies.company_id
                ORDER BY jobs.created_at DESC
                """
            )

            job_list = cursor.fetchall()

        return render_template(
            "jobs.html",
            jobs=job_list
        )

    finally:

        connection.close()


# =====================================
# APPLY FOR JOB
# =====================================

@app.route("/apply/<int:job_id>", methods=["POST"])
def apply(job_id):

    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") != "candidate":
        return "Only candidates can apply."

    resume_file = request.files.get("resume")

    if not resume_file or resume_file.filename == "":
        return "Please upload your resume."

    if not allowed_file(resume_file.filename):
        return "Only PDF, DOC and DOCX files are allowed."

    connection = get_connection()

    saved_file_path = None

    try:

        with connection.cursor() as cursor:

            cursor.execute(
                "SELECT job_id FROM jobs WHERE job_id = %s",
                (job_id,)
            )

            if not cursor.fetchone():
                return "Job not found."

            cursor.execute(
                """
                SELECT application_id
                FROM applications
                WHERE user_id = %s AND job_id = %s
                """,
                (session["user_id"], job_id)
            )

            if cursor.fetchone():
                return "You have already applied for this job."

            os.makedirs(UPLOAD_FOLDER, exist_ok=True)

            original_name = secure_filename(
                resume_file.filename
            )

            extension = original_name.rsplit(".", 1)[1].lower()

            filename = f"{uuid.uuid4().hex}.{extension}"

            saved_file_path = os.path.join(
                UPLOAD_FOLDER,
                filename
            )

            resume_file.save(saved_file_path)

            resume_path = f"/static/resumes/{filename}"

            cursor.execute(
                """
                INSERT INTO applications
                (user_id, job_id, resume)
                VALUES (%s, %s, %s)
                """,
                (
                    session["user_id"],
                    job_id,
                    resume_path
                )
            )

        connection.commit()

        return redirect("/my-applications")

    except Exception:

        connection.rollback()

        if saved_file_path and os.path.exists(saved_file_path):
            os.remove(saved_file_path)

        raise

    finally:

        connection.close()


# =====================================
# POST JOB
# =====================================

@app.route("/post-job", methods=["GET", "POST"])
def post_job():

    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") != "employer":
        return "Only employers can post jobs."

    if request.method == "POST":

        company_name = request.form.get("company_name")
        job_title = request.form.get("job_title")
        job_description = request.form.get("job_description")
        location = request.form.get("location")
        salary = request.form.get("salary")
        job_type = request.form.get("job_type")

        if not all([
            company_name,
            job_title,
            job_description,
            location,
            job_type
        ]):
            return "Please fill all required fields."

        connection = get_connection()

        try:

            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT company_id
                    FROM companies
                    WHERE email = %s
                    """,
                    (session["email"],)
                )

                company = cursor.fetchone()

                if company:

                    company_id = company["company_id"]

                    cursor.execute(
                        """
                        UPDATE companies
                        SET company_name = %s,
                            phone = (
                                SELECT phone
                                FROM users
                                WHERE id = %s
                            ),
                            location = %s
                        WHERE company_id = %s
                        """,
                        (
                            company_name,
                            session["user_id"],
                            location,
                            company_id
                        )
                    )

                else:

                    cursor.execute(
                        """
                        INSERT INTO companies
                        (company_name, email, phone, location)
                        SELECT %s, email, phone, %s
                        FROM users
                        WHERE id = %s
                        """,
                        (
                            company_name,
                            location,
                            session["user_id"]
                        )
                    )

                    company_id = cursor.lastrowid

                cursor.execute(
                    """
                    INSERT INTO jobs
                    (
                        company_id,
                        job_title,
                        job_description,
                        location,
                        salary,
                        job_type
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        company_id,
                        job_title,
                        job_description,
                        location,
                        salary,
                        job_type
                    )
                )

            connection.commit()

            return redirect("/my-jobs")

        except Exception:

            connection.rollback()

            raise

        finally:

            connection.close()

    return render_template("post_job.html")


# =====================================
# MY JOBS
# =====================================

@app.route("/my-jobs")
def my_jobs():

    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") != "employer":
        return "Access denied."

    connection = get_connection()

    try:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT jobs.*, companies.company_name
                FROM jobs
                INNER JOIN companies
                ON jobs.company_id = companies.company_id
                WHERE companies.email = %s
                ORDER BY jobs.created_at DESC
                """,
                (session["email"],)
            )

            job_list = cursor.fetchall()

        return render_template(
            "my_jobs.html",
            jobs=job_list
        )

    finally:

        connection.close()


# =====================================
# MY APPLICATIONS
# =====================================

@app.route("/my-applications")
def my_applications():

    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") != "candidate":
        return "Access denied."

    connection = get_connection()

    try:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    applications.application_id,
                    applications.status,
                    applications.applied_at,
                    jobs.job_title,
                    jobs.location,
                    jobs.salary,
                    companies.company_name
                FROM applications
                INNER JOIN jobs
                ON applications.job_id = jobs.job_id
                INNER JOIN companies
                ON jobs.company_id = companies.company_id
                WHERE applications.user_id = %s
                ORDER BY applications.applied_at DESC
                """,
                (session["user_id"],)
            )

            application_list = cursor.fetchall()

        return render_template(
            "my_applications.html",
            applications=application_list
        )

    finally:

        connection.close()


# =====================================
# EMPLOYER APPLICATIONS
# =====================================

@app.route("/employer-applications")
def employer_applications():

    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") != "employer":
        return "Access denied."

    connection = get_connection()

    try:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    applications.application_id,
                    applications.status,
                    applications.applied_at,
                    applications.resume,
                    users.full_name,
                    users.email,
                    jobs.job_title
                FROM applications
                INNER JOIN jobs
                ON applications.job_id = jobs.job_id
                INNER JOIN companies
                ON jobs.company_id = companies.company_id
                INNER JOIN users
                ON applications.user_id = users.id
                WHERE companies.email = %s
                ORDER BY applications.applied_at DESC
                """,
                (session["email"],)
            )

            application_list = cursor.fetchall()

        return render_template(
            "employer_applications.html",
            applications=application_list
        )

    finally:

        connection.close()


# =====================================
# UPDATE APPLICATION STATUS
# =====================================

@app.route(
    "/update-application/<int:application_id>",
    methods=["POST"]
)
def update_application(application_id):

    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") != "employer":
        return "Access denied."

    status = request.form.get("status")

    if status not in ["Pending", "Accepted", "Rejected"]:
        return "Invalid application status."

    connection = get_connection()

    try:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                UPDATE applications
                INNER JOIN jobs
                ON applications.job_id = jobs.job_id
                INNER JOIN companies
                ON jobs.company_id = companies.company_id
                SET applications.status = %s
                WHERE applications.application_id = %s
                AND companies.email = %s
                """,
                (
                    status,
                    application_id,
                    session["email"]
                )
            )

        connection.commit()

        return redirect("/employer-applications")

    finally:

        connection.close()


# =====================================
# LOGOUT
# =====================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# =====================================
# RUN APP
# =====================================

if __name__ == "__main__":

    app.run(debug=True)