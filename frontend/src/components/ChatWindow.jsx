import { useState } from 'react'
import { postQuery } from '../api/client'

export default function ChatWindow({ onNewInteraction }) {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    const q = question.trim()
    if (!q || submitting) return

    setSubmitting(true)
    setQuestion('')
    try {
      const data = await postQuery(q)
      setMessages((prev) => [
        ...prev,
        { question: q, answer: data.answer, warnings: data.warnings, stale: data.stale },
      ])
    } catch (err) {
      setMessages((prev) => [...prev, { question: q, error: err.message, errorCode: err.code }])
    } finally {
      setSubmitting(false)
      onNewInteraction?.()
    }
  }

  return (
    <div className="chat-window">
      <div className="chat-messages">
        {messages.length === 0 && (
          <p className="chat-empty">Ask a weather question to get started, e.g. "Will it rain in Paris tomorrow?"</p>
        )}
        {messages.map((m, i) => (
          <div key={i} className="chat-turn">
            <div className="chat-bubble chat-bubble-question">{m.question}</div>
            {m.error ? (
              <div className="chat-bubble chat-bubble-error">
                {m.error}
                {m.errorCode && <span className="error-code">{m.errorCode}</span>}
              </div>
            ) : (
              <div className="chat-bubble chat-bubble-answer">
                <div>{m.answer}</div>
                {m.stale && <span className="badge badge-stale">stale data</span>}
                {m.warnings?.map((w, wi) => (
                  <div key={wi} className="chat-warning">
                    {w}
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
        {submitting && <div className="chat-bubble chat-bubble-pending">Thinking...</div>}
      </div>
      <form onSubmit={handleSubmit} className="chat-input-row">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="What's the weather like in..."
          disabled={submitting}
        />
        <button type="submit" disabled={submitting || !question.trim()}>
          {submitting ? 'Asking...' : 'Ask'}
        </button>
      </form>
    </div>
  )
}
