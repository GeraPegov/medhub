document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("ai-form")
    const input = document.getElementById("ai-question")
    const button = document.getElementById("ai-submit")
    const answerBlock = document.getElementById("ai-answer")

    if (!form || !input || !button || !answerBlock) {
        return
    }

    function showAnswer(text, isError = false) {
        // textContent, а не innerHTML: ответ нейросети не должен выполняться как разметка
        answerBlock.textContent = text
        answerBlock.classList.toggle("ai-answer--error", isError)
        answerBlock.hidden = false
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault()

        const question = input.value.trim()
        if (question.length < 2) {
            return
        }

        const csrfToken = document
            .querySelector('meta[name="csrf-token"]')
            ?.getAttribute("content")

        button.disabled = true
        showAnswer("Нейросеть думает…")

        try {
            const res = await fetch("/ai/ask", {
                method: "POST",
                headers: {
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrfToken ?? "",
                },
                body: JSON.stringify({ question }),
            })
            const data = await res.json().catch(() => ({}))

            if (res.status === 422) {
                showAnswer("Вопрос должен быть от 2 до 500 символов.", true)
            } else if (!res.ok) {
                showAnswer(data.error ?? "Не удалось получить ответ. Попробуйте позже.", true)
            } else {
                showAnswer(data.answer ?? "")
            }
        } catch (error) {
            console.error("Failed to ask the neural network", error)
            showAnswer("Не удалось получить ответ. Попробуйте позже.", true)
        } finally {
            button.disabled = false
        }
    })
})
