import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { useAuth } from '../hooks/useAuth'

interface Conversation {
  id: string
  contact: {
    wa_id: string
    display_name: string
  }
  status: string
  assigned_agent: {
    name: string
  } | null
  message_count: number
  updated_at: string
}

export default function InboxPage() {
  const { tenantId } = useAuth()
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState<string>('')

  useEffect(() => {
    fetchConversations()

    // Set up WebSocket for real-time updates
    if (tenantId) {
      const token = localStorage.getItem('auth_token')
      const ws = new WebSocket(
        `ws://${window.location.host}/ws/${tenantId}?token=${token}`
      )

      ws.onopen = () => console.log('WebSocket connected')
      ws.onmessage = (event) => {
        const message = JSON.parse(event.data)
        if (message.type === 'message' || message.type === 'escalation') {
          fetchConversations()
        }
      }

      return () => ws.close()
    }
  }, [tenantId])

  const fetchConversations = async () => {
    try {
      const params = statusFilter ? { status_filter: statusFilter } : {}
      const response = await axios.get(`/api/conversations`, { params })
      setConversations(response.data)
    } catch (error) {
      console.error('Error fetching conversations:', error)
    } finally {
      setLoading(false)
    }
  }

  const getStatusColor = (status: string) => {
    const colors: Record<string, string> = {
      ai_handled: 'bg-blue-100 text-blue-800',
      escalated: 'bg-yellow-100 text-yellow-800',
      closed: 'bg-green-100 text-green-800',
    }
    return colors[status] || 'bg-gray-100 text-gray-800'
  }

  const formatTime = (timestamp: string) => {
    const date = new Date(timestamp)
    const now = new Date()
    const diff = now.getTime() - date.getTime()
    const minutes = Math.floor(diff / 60000)
    const hours = Math.floor(diff / 3600000)
    const days = Math.floor(diff / 86400000)

    if (minutes < 1) return 'now'
    if (minutes < 60) return `${minutes}m ago`
    if (hours < 24) return `${hours}h ago`
    return `${days}d ago`
  }

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-gray-900 mb-4">Inbox</h1>
        
        <div className="flex gap-4">
          <button
            onClick={() => { setStatusFilter(''); fetchConversations() }}
            className={`px-4 py-2 rounded-lg ${statusFilter === '' ? 'bg-primary text-white' : 'bg-gray-200 text-gray-700'}`}
          >
            All
          </button>
          <button
            onClick={() => { setStatusFilter('ai_handled'); fetchConversations() }}
            className={`px-4 py-2 rounded-lg ${statusFilter === 'ai_handled' ? 'bg-primary text-white' : 'bg-gray-200 text-gray-700'}`}
          >
            AI Handled
          </button>
          <button
            onClick={() => { setStatusFilter('escalated'); fetchConversations() }}
            className={`px-4 py-2 rounded-lg ${statusFilter === 'escalated' ? 'bg-primary text-white' : 'bg-gray-200 text-gray-700'}`}
          >
            Escalated
          </button>
        </div>
      </div>

      {loading ? (
        <div className="text-center py-12">
          <div className="inline-block animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary"></div>
        </div>
      ) : conversations.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center">
          <p className="text-gray-500">No conversations yet</p>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          {conversations.map((conversation) => (
            <Link
              key={conversation.id}
              to={`/conversations/${conversation.id}`}
              className="border-b hover:bg-gray-50 transition p-4 flex items-center justify-between"
            >
              <div className="flex-1">
                <h3 className="font-semibold text-gray-900">
                  {conversation.contact.display_name || conversation.contact.wa_id}
                </h3>
                <p className="text-sm text-gray-500">
                  {conversation.message_count} messages
                </p>
              </div>

              <div className="flex items-center gap-4">
                <span className={`px-3 py-1 rounded-full text-xs font-semibold ${getStatusColor(conversation.status)}`}>
                  {conversation.status.replace('_', ' ').toUpperCase()}
                </span>
                <span className="text-sm text-gray-400">
                  {formatTime(conversation.updated_at)}
                </span>
                <span className="text-gray-400">›</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
