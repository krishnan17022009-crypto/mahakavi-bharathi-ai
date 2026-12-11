const chatForm = document.getElementById("chatForm");
const input = document.getElementById("userInput");
const chatMessages = document.getElementById("chatMessages");
const sendButton = document.getElementById("sendButton");
const languageSelect = document.getElementById("languageSelect");
let isSending = false;

function addParagraph(parent, text, className) {
    if (!text) return;
    const paragraph = document.createElement("p");
    if (className) paragraph.className = className;
    paragraph.textContent = text;
    parent.appendChild(paragraph);
}

function addLink(parent, href, label) {
    try {
        const url = new URL(href);
        if (url.protocol !== "https:") return;
        const link = document.createElement("a");
        link.href = url.href;
        link.textContent = label;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        parent.appendChild(link);
    } catch (error) {
        console.warn("Ignored invalid source URL", error);
    }
}

function appendMessage(role, text) {
    const article = document.createElement("article");
    article.className = `message ${role === "user" ? "user-message" : "assistant-message"}`;
    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    addParagraph(bubble, text);
    article.appendChild(bubble);
    chatMessages.appendChild(article);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return article;
}

function appendMessageWithAttachments(role, text, options = {}) {
    const article = document.createElement("article");
    article.className = `message ${role === "user" ? "user-message" : "assistant-message"}`;
    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    addParagraph(bubble, text);

    if (options.notice) addParagraph(bubble, options.notice, "response-notice");

    if (options.poem) {
        const card = document.createElement("section");
        card.className = "poem-card";
        const isTamil = options.language === "ta";
        addParagraph(card, isTamil ? "பரிந்துரைக்கப்படும் கவிதை" : "A poem to explore", "card-eyebrow");
        const title = document.createElement("h3");
        title.textContent = isTamil ? options.poem.title_ta : options.poem.title;
        card.appendChild(title);
        const originalText = isTamil
            ? (options.poem.original_text_ta || options.poem.original_text)
            : options.poem.original_text;
        if (originalText) {
            addParagraph(card, isTamil ? "மூல தமிழ்க் கவிதை (சரிபார்க்கப்பட்ட பகுதி):" : "Original Tamil excerpt (verified):", "card-eyebrow");
            addParagraph(card, originalText, "poem-original");
        }
        addParagraph(card, isTamil ? options.poem.interpretation_ta : options.poem.interpretation);
        addParagraph(
            card,
            isTamil
                ? `உணர்வுடன் தொடர்பு: ${options.poem.mood_fit_ta}`
                : `Mood connection: ${options.poem.mood_fit}`,
            "mood-fit"
        );
        addParagraph(card, options.poem.text_note, "response-notice");
        if (options.poem.full_text_verified) {
            addLink(
                card,
                options.poem.full_text_url,
                isTamil ? "அசல் Project Madurai பக்கத்தைத் திற" : "Open original Project Madurai page"
            );
        } else {
            addLink(
                card,
                options.poem.full_text_url,
                isTamil ? "Project Madurai பட்டியலைத் திற" : "Open Project Madurai catalogue"
            );
        }
        if (options.poem.source && options.poem.source.url !== options.poem.full_text_url) {
            addLink(
                card,
                options.poem.source.url,
                isTamil
                    ? `மூலம் · ${options.poem.source.source}`
                    : `Verify title · ${options.poem.source.source}`
            );
        }
        bubble.appendChild(card);
    }

    if (options.gallery && Array.isArray(options.gallery.sections)) {
        const gallery = document.createElement("section");
        gallery.className = "image-gallery";
        options.gallery.sections.forEach((section) => {
            const group = document.createElement("section");
            group.className = "gallery-section";
            const heading = document.createElement("h3");
            heading.textContent = section.person;
            group.appendChild(heading);
            addParagraph(group, section.relationship, "gallery-relationship");
            if (section.relationship_source && section.relationship_source.url) {
                addLink(
                    group,
                    section.relationship_source.url,
                    section.relationship_source.verified
                        ? "Verified relationship source"
                        : "Relationship reference"
                );
            }
            if (section.images && section.images.length) {
                section.images.forEach((image) => addImageCard(group, image));
            } else {
                addParagraph(
                    group,
                    section.message || "An authenticated historical photograph could not be located for this family member.",
                    "response-notice"
                );
            }
            gallery.appendChild(group);
        });
        bubble.appendChild(gallery);
    } else if (options.image) {
        addImageCard(bubble, options.image);
    }

    if (Array.isArray(options.sources) && options.sources.length) {
        const sourceList = document.createElement("div");
        sourceList.className = "source-list";
        const heading = document.createElement("p");
        heading.className = "card-eyebrow";
        heading.textContent = "Sources";
        sourceList.appendChild(heading);
        options.sources.forEach((source) => {
            const card = document.createElement("div");
            card.className = "source-card";
            addLink(card, source.url, source.title || source.source);
            const details = document.createElement("span");
            const score = Number.isFinite(source.relevance_score)
                ? ` · ${Math.round(source.relevance_score * 100)}% match`
                : "";
            details.textContent = `${source.source} · ${source.language === "ta" ? "தமிழ்" : "English"}${score}`;
            card.appendChild(details);
            sourceList.appendChild(card);
        });
        bubble.appendChild(sourceList);
    }

    article.appendChild(bubble);
    chatMessages.appendChild(article);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return article;
}

function isProjectMaduraiTextUrl(href) {
    try {
        const url = new URL(href);
        return url.protocol === "https:"
            && url.hostname === "www.projectmadurai.org"
            && url.pathname.startsWith("/pm_etexts/utf8/");
    } catch (_error) {
        return false;
    }
}

function addImageCard(parent, image) {
    const card = document.createElement("section");
    card.className = "image-card";
    const anchor = document.createElement("a");
    anchor.href = image.original_url;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    anchor.setAttribute("aria-label", `Open original image: ${image.title}`);
    const picture = document.createElement("img");
    picture.src = image.thumbnail_url;
    picture.alt = `${image.person || "Historical image"}: ${image.title}`;
    picture.loading = "lazy";
    anchor.appendChild(picture);
    card.appendChild(anchor);
    const caption = document.createElement("div");
    if (image.person) addParagraph(caption, image.person, "image-person");
    if (image.relationship) addParagraph(caption, image.relationship, "image-relationship");
    addParagraph(caption, image.title, "image-title");
    if (image.description) addParagraph(caption, image.description, "image-description");
    if (image.verification_note) addParagraph(caption, image.verification_note, "image-description");
    addParagraph(caption, `Attribution: ${image.attribution || "See source page"} · ${image.license}`);
    addParagraph(caption, `Source: ${image.source || "Wikimedia Commons"}`);
    addLink(caption, image.source_url, "Original source and licence");
    card.appendChild(caption);
    parent.appendChild(card);
}

function addTypingIndicator() {
    const article = document.createElement("article");
    article.className = "message assistant-message";
    article.setAttribute("aria-label", "MAHAKAVI AI is thinking");
    const bubble = document.createElement("div");
    bubble.className = "message-bubble typing-indicator";
    for (let index = 0; index < 3; index += 1) {
        bubble.appendChild(document.createElement("span"));
    }
    article.appendChild(bubble);
    chatMessages.appendChild(article);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return article;
}

async function sendMessage(messageOverride) {
    const message = (messageOverride || input.value).trim();
    if (!message || isSending) return;

    isSending = true;
    appendMessage("user", message);
    input.value = "";
    input.style.height = "auto";
    sendButton.disabled = true;
    const typing = addTypingIndicator();
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 135000);

    try {
        const response = await fetch("/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message, language: languageSelect.value }),
            credentials: "same-origin",
            signal: controller.signal,
        });
        let data;
        try {
            data = await response.json();
        } catch (_error) {
            throw new Error("The assistant returned an unreadable response.");
        }
        if (!response.ok && !data.answer) {
            throw new Error("The assistant couldn't complete that request.");
        }
        typing.remove();
        appendMessage("assistant", data.answer || "I couldn't form a response. Please try again.", data);
    } catch (error) {
        typing.remove();
        appendMessage(
            "assistant",
            error.name === "AbortError"
                ? "The local model took too long to respond. Please try again or check Ollama."
                : "Sorry, I couldn't reach the assistant just now. Check Ollama and try again."
        );
        console.error("Chat request failed", error);
    } finally {
        window.clearTimeout(timeoutId);
        isSending = false;
        sendButton.disabled = false;
        input.focus();
    }
}

chatForm.addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage();
});

input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
});

document.querySelectorAll(".suggestion").forEach((button) => {
    button.addEventListener("click", () => sendMessage(button.dataset.prompt || ""));
});

document.getElementById("clearButton").addEventListener("click", async () => {
    try {
        const response = await fetch("/clear", { method: "POST", credentials: "same-origin" });
        if (!response.ok) throw new Error("Unable to clear the conversation.");
        chatMessages.replaceChildren();
        appendMessage("assistant", "Vanakkam! Welcome back. What would you like to explore?");
        input.focus();
    } catch (error) {
        appendMessage("assistant", "I couldn't clear the chat. Please refresh the page and try again.");
        console.error("Clear chat failed", error);
    }
});

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const voiceButton = document.getElementById("voiceButton");
const voiceStatus = document.getElementById("voiceStatus");
let recognition = null;
let isListening = false;

function setVoiceState(listening, statusText = "") {
    isListening = listening;
    voiceButton.classList.toggle("is-listening", listening);
    voiceButton.setAttribute("aria-label", listening ? "Stop voice input" : "Start voice input");
    voiceButton.title = listening ? "Stop voice input" : "Voice input";
    voiceStatus.textContent = statusText;
}

if (!SpeechRecognition) {
    voiceButton.disabled = true;
    voiceButton.title = "Voice input is not supported by this browser";
    voiceStatus.textContent = "Voice input is not supported by this browser. Please type your message.";
} else {
    voiceButton.addEventListener("click", () => {
        if (isListening) {
            recognition.stop();
            setVoiceState(false, "Voice input stopped. Edit the preview, then send.");
            return;
        }
        recognition = recognition || new SpeechRecognition();
        recognition.lang = languageSelect.value === "ta" ? "ta-IN" : "en-IN";
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.onstart = () => setVoiceState(true, "Listening… speak now.");
        recognition.onresult = (event) => {
            let finalText = "";
            let interimText = "";
            for (let index = event.resultIndex; index < event.results.length; index += 1) {
                const transcript = event.results[index][0].transcript;
                if (event.results[index].isFinal) finalText += transcript;
                else interimText += transcript;
            }
            if (finalText) input.value = (input.value + " " + finalText).trim();
            else if (interimText) input.value = interimText;
            input.dispatchEvent(new Event("input"));
            setVoiceState(true, interimText ? `Preview: ${interimText}` : "Speech recognised. You can edit it before sending.");
        };
        recognition.onerror = (event) => {
            const messages = {
                "not-allowed": "Microphone permission was denied. Allow microphone access in your browser and try again.",
                "audio-capture": "No microphone was found or it could not be accessed.",
                "network": "Browser speech recognition could not reach its network service.",
                "no-speech": "No speech was detected. Please try again.",
                "service-not-allowed": "This browser blocked speech recognition."
            };
            setVoiceState(false, messages[event.error] || `Voice input failed (${event.error}). You can type instead.`);
        };
        recognition.onend = () => {
            if (isListening) setVoiceState(false, "Voice input ended. Edit the text before sending.");
        };
        try {
            recognition.start();
        } catch (error) {
            setVoiceState(false, "Voice recognition is already running or unavailable. Please try again.");
        }
    });
}
