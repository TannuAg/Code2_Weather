import { useCallback, useEffect, useState } from 'react'
import { getHistory } from '../api/client'

const PAGE_SIZE = 10

export default function HistoryPanel({ refreshKey }) {
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const load = useCallback(async (newOffset) => {
    setLoading(true)
    setError(null)
    try {
      const data = await getHistory({ limit: PAGE_SIZE, offset: newOffset })
      setItems(data.items)
      setTotal(data.total)
      setOffset(newOffset)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(0)
  }, [refreshKey, load])

  return (
    <div className="history-panel">
      <h2>History</h2>
      {error && <p className="error-text">{error}</p>}
      <ul className="history-list">
        {items.map((item) => (
          <li key={item.id} className="history-item">
            <div className="history-query">{item.raw_query}</div>
            {item.error_code ? (
              <div className="history-answer history-answer-error">Error: {item.error_code}</div>
            ) : (
              <div className="history-answer">{item.final_answer}</div>
            )}
            <div className="history-meta">
              {new Date(item.created_at).toLocaleString()}
              {item.is_stale && ' · stale'}
            </div>
          </li>
        ))}
        {items.length === 0 && !loading && <li className="history-empty">No questions asked yet.</li>}
      </ul>
      <div className="history-pagination">
        <button disabled={offset === 0 || loading} onClick={() => load(Math.max(0, offset - PAGE_SIZE))}>
          Previous
        </button>
        <span>
          {total === 0 ? '0' : `${offset + 1}-${Math.min(offset + PAGE_SIZE, total)}`} of {total}
        </span>
        <button disabled={offset + PAGE_SIZE >= total || loading} onClick={() => load(offset + PAGE_SIZE)}>
          Next
        </button>
      </div>
    </div>
  )
}
