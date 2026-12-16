```javascript
// ==================================
// AbilityHire - JavaScript
// ==================================


// ==================================
// STICKY NAVBAR
// ==================================

const header = document.querySelector("header");

if (header) {

    window.addEventListener("scroll", () => {

        if (window.scrollY > 80) {
            header.classList.add("sticky");
        } else {
            header.classList.remove("sticky");
        }

    });

}


// ==================================
// SCROLL TO TOP BUTTON
// ==================================

const topBtn = document.getElementById("topBtn");

if (topBtn) {

    function handleTopButton() {

        if (window.scrollY > 400) {
            topBtn.style.display = "flex";
        } else {
            topBtn.style.display = "none";
        }

    }

    window.addEventListener("scroll", handleTopButton);

    topBtn.addEventListener("click", () => {

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });

    });

    handleTopButton();

}


// ==================================
// ACTIVE NAVBAR LINK
// ==================================

const sections = document.querySelectorAll("section[id]");
const navLinks = document.querySelectorAll(".nav-links a");

if (sections.length > 0 && navLinks.length > 0) {

    function updateActiveLink() {

        let current = "";

        sections.forEach(section => {

            const sectionTop = section.offsetTop - 150;

            if (window.scrollY >= sectionTop) {
                current = section.getAttribute("id");
            }

        });

        navLinks.forEach(link => {

            link.classList.remove("active");

            if (link.getAttribute("href") === "#" + current) {
                link.classList.add("active");
            }

        });

    }

    window.addEventListener("scroll", updateActiveLink);

    updateActiveLink();

}


// ==================================
// REVEAL ANIMATION
// ==================================

const cards = document.querySelectorAll(
    ".job-card, .feature-card, .step-card, .company-card, .point"
);

function revealCards() {

    const trigger = window.innerHeight - 100;

    cards.forEach(card => {

        const cardTop = card.getBoundingClientRect().top;

        if (cardTop < trigger) {

            card.style.opacity = "1";

            card.style.transform = "translateY(0)";

        }

    });

}

if (cards.length > 0) {

    cards.forEach(card => {

        card.style.opacity = "0";

        card.style.transform = "translateY(40px)";

        card.style.transition = "0.6s ease";

    });

    window.addEventListener("scroll", revealCards);

    window.addEventListener("load", revealCards);

    // Initial check
    revealCards();

}


// ==================================
// END OF ABILITYHIRE JAVASCRIPT
// ==================================
```
