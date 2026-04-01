export {};

type ChatResponse = {
    answer: string;
    conversation_id?: string;
    matched: string;
    mode: "direct" | "generated" | "generated_no_context" | "fallback";
    score: number;
    model_understanding: string;
    retrieved_faqs: Array<{
        question: string;
        answer: string;
        link?: string;
        score: number;
    }>;
    faiss_raw_count: number;
    faiss_filtered_count: number;
    faiss_top_score: number;
    min_similarity_threshold: number;
    lexical_candidate_count: number;
    lexical_returned_count: number;
    min_token_overlap_ratio: number;
    retrieval_strategy: "faiss" | "lexical" | "none";
    model_status?: string;
    model_error?: string;
    model_think_time_seconds?: number;
    model_load_time_seconds?: number;
};

type DebugEntry = {
    matched: string;
    mode: string;
    score: number;
    modelUnderstanding: string;
    retrievedFaqs: Array<{
        question: string;
        answer: string;
        link?: string;
        score: number;
    }>;
    statusLine: string;
};

const API_BASE = "http://127.0.0.1:8000";
const CONVERSATION_STORAGE_KEY = "nustabot_conversation_id";

function getConversationId(): string {
    const existing = localStorage.getItem(CONVERSATION_STORAGE_KEY);
    if (existing) return existing;

    const newId =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
            ? crypto.randomUUID()
            : `conv-${Date.now()}`;
    localStorage.setItem(CONVERSATION_STORAGE_KEY, newId);
    return newId;
}

let conversationId = getConversationId();

const els = {
    input: document.getElementById("questionInput") as HTMLInputElement,
    askButton: document.getElementById("askButton") as HTMLButtonElement,
    clearButton: document.getElementById("clearButton") as HTMLButtonElement,
    chatWindow: document.getElementById("chatWindow") as HTMLDivElement,
    emptyChatState: document.getElementById("emptyChatState") as HTMLDivElement,
    debugHistory: document.getElementById("debugHistory") as HTMLDivElement,
    statusText: document.getElementById("statusText") as HTMLDivElement,
};

const debugEntries: DebugEntry[] = [];

async function checkHealth(): Promise<void> {
    try {
        const res = await fetch(`${API_BASE}/health`);
        if (!res.ok) throw new Error("health check failed");
        els.statusText.textContent = "Backend: online";
    } catch {
        els.statusText.textContent = "Backend: offline or not started";
    }
}

function setLoading(isLoading: boolean): void {
    els.askButton.disabled = isLoading;
    els.clearButton.disabled = isLoading;
    els.askButton.textContent = isLoading ? "Thinking..." : "Ask";
}

function clearConversation(): void {
    const newConversationId =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
            ? crypto.randomUUID()
            : `conv-${Date.now()}`;
    conversationId = newConversationId;
    localStorage.setItem(CONVERSATION_STORAGE_KEY, conversationId);

    els.chatWindow.innerHTML =
        `<div id="emptyChatState" class="empty-chat">Start a conversation by asking a question.</div>`;
    els.debugHistory.textContent = "No debug entries yet.";
    debugEntries.length = 0;
    els.statusText.textContent = "Conversation cleared. Start a new query.";
    els.input.focus();
}

function escapeHtml(text: string): string {
    return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function renderFaqList(faqs: ChatResponse["retrieved_faqs"]): string {
    if (!faqs || faqs.length === 0) return "<div class=\"line\">No FAQs passed threshold.</div>";
    return faqs
        .map(
            (item) =>
                `<div class="faq-item">` +
                `<div class="q">Q: ${escapeHtml(item.question)}</div>` +
                `<div class="a">A: ${escapeHtml(item.answer)}</div>` +
                `<div class="a">Link: ${item.link ? escapeHtml(item.link) : "-"}</div>` +
                `</div>`
        )
        .join("");
}

function pushMessage(role: "user" | "assistant", text: string, data?: ChatResponse): void {
    if (els.emptyChatState) {
        els.emptyChatState.remove();
    }

    const wrapper = document.createElement("div");
    wrapper.className = `message ${role}`;

    const label = document.createElement("div");
    label.className = "message-label";
    label.textContent = role === "user" ? "You" : "Nustabot";
    wrapper.appendChild(label);

    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = text;
    wrapper.appendChild(bubble);

    if (role === "assistant" && data) {
        const details = document.createElement("details");
        details.className = "debug-card";

        const summary = document.createElement("summary");
        summary.textContent = "Show debug fields for this reply";
        details.appendChild(summary);

        const debug = document.createElement("div");
        debug.className = "debug-content";
        debug.innerHTML =
            `<div class="meta-grid">` +
            `<div class="chip"><b>Matched:</b> ${escapeHtml(data.matched || "-")}</div>` +
            `<div class="chip"><b>Mode:</b> ${escapeHtml(data.mode || "-")}</div>` +
            `<div class="chip"><b>Score:</b> ${Number(data.score || 0).toFixed(3)}</div>` +
            `<div class="chip"><b>Think:</b> ${Number(data.model_think_time_seconds || 0).toFixed(2)}s</div>` +
            `<div class="chip"><b>Load:</b> ${Number(data.model_load_time_seconds || 0).toFixed(2)}s</div>` +
            `</div>` +
            `<div><b>Model Understanding:</b><div class="line">${escapeHtml(data.model_understanding || "-")}</div></div>` +
            `<div><b>Retrieved FAQs:</b><div class="faq-list">${renderFaqList(data.retrieved_faqs)}</div></div>`;

        details.appendChild(debug);
        wrapper.appendChild(details);
    }

    els.chatWindow.appendChild(wrapper);
    els.chatWindow.scrollTop = els.chatWindow.scrollHeight;
}

function updateDebugTimeline(entry: DebugEntry): void {
    debugEntries.unshift(entry);

    if (debugEntries.length > 15) {
        debugEntries.length = 15;
    }

    els.debugHistory.innerHTML = debugEntries
        .map(
            (item, index) =>
                `<div class="debug-entry">` +
                `<div><b>Reply #${debugEntries.length - index}</b></div>` +
                `<div class="line"><b>Matched:</b> ${escapeHtml(item.matched || "-")}</div>` +
                `<div class="line"><b>Mode:</b> ${escapeHtml(item.mode || "-")} | <b>Score:</b> ${Number(item.score || 0).toFixed(3)}</div>` +
                `<div class="line"><b>Understanding:</b> ${escapeHtml(item.modelUnderstanding || "-")}</div>` +
                `<div class="line">${escapeHtml(item.statusLine)}</div>` +
                `</div>`
        )
        .join("");
}

function renderResponse(data: ChatResponse): void {
    pushMessage("assistant", data.answer, data);

    const statusLine =
        `Done. strategy=${data.retrieval_strategy || "unknown"}, FAISS raw=${data.faiss_raw_count || 0}, ` +
        `filtered=${data.faiss_filtered_count || 0}, ` +
        `top=${Number(data.faiss_top_score || 0).toFixed(3)}, ` +
        `threshold=${Number(data.min_similarity_threshold || 0).toFixed(2)}, ` +
        `lexical candidates=${data.lexical_candidate_count || 0}, lexical returned=${data.lexical_returned_count || 0}, ` +
        `token overlap>=${Number(data.min_token_overlap_ratio || 0).toFixed(2)}, model=${data.model_status ?? "unknown"}, ` +
        `think=${Number(data.model_think_time_seconds || 0).toFixed(2)}s, load=${Number(data.model_load_time_seconds || 0).toFixed(2)}s`;

    els.statusText.textContent = statusLine;
    if (data.model_error) {
        els.statusText.textContent = `${statusLine} | model error=${data.model_error}`;
    }

    updateDebugTimeline({
        matched: data.matched,
        mode: data.mode,
        score: data.score,
        modelUnderstanding: data.model_understanding,
        retrievedFaqs: data.retrieved_faqs,
        statusLine,
    });
}

async function sendQuestion(): Promise<void> {
    const question = els.input.value.trim();
    if (!question) {
        els.statusText.textContent = "Please type a question first.";
        return;
    }

    setLoading(true);
    els.statusText.textContent = "Querying assistant...";
    pushMessage("user", question);
    els.input.value = "";

    try {
        const res = await fetch(`${API_BASE}/chat`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({ question, conversation_id: conversationId }),
        });

        if (!res.ok) {
            const errorBody = await res.text();
            throw new Error(errorBody || "Request failed");
        }

        const data = (await res.json()) as ChatResponse;
        if (data.conversation_id) {
            conversationId = data.conversation_id;
            localStorage.setItem(CONVERSATION_STORAGE_KEY, conversationId);
        }
        renderResponse(data);
    } catch (error) {
        const message = error instanceof Error ? error.message : "Unknown error";
        els.statusText.textContent = `Request failed: ${message}`;
        pushMessage("assistant", `Request failed: ${message}`);
    } finally {
        setLoading(false);
    }
}

els.askButton.addEventListener("click", () => {
    void sendQuestion();
});

els.clearButton.addEventListener("click", () => {
    clearConversation();
});

els.input.addEventListener("keydown", (event: KeyboardEvent) => {
    if (event.key === "Enter") {
        event.preventDefault();
        void sendQuestion();
    }
});

void checkHealth();
