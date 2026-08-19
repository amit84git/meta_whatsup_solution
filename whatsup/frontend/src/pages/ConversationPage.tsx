import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import axios from 'axios'

interface Message {
  id: string
  direction: string
  message_type: string
  content: string
  status: string
  created_at: string
}

interface Conversation {
  id: string
  contact: {
    wa_id: string
    display_name: string
  }
  status: string
  messages: Message[]
}

export default function ConversationPage() {
  const { conversationId } = useParams<{ conversationId: string }>()
  const navigate = useNavigate()
  const [conversation, setConversation] = useState<Conversation | null>(null)
  const [messageContent, setMessageContent] = useState('')
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)

  useEffect(() => {
    fetchConversation()
  }, [conversationId])

  const fetchConversation = async () => {
    try {
      const response = await axios.get(`/api/conversations/${conversationId}`)
      setConversation(response.data)
    } catch (error) {
      console.error('Error fetching conversation:', error)
      navigate('/inbox')
    } finally {
      setLoading(false)
    }
  }

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!messageContent.trim()) return

    setSending(true)
    try {
      await axios.post(`/api/conversations/${conversationId}/messages`, {
        conversation_id: conversationId,
        content: messageContent,
        message_type: 'text',
      })

      setMessageContent('')
      fetchConversation()
    } catch (error) {
      console.error('Error sending message:', error)
      alert('Failed to send message')
    } finally {
      setSending(false)
    }
  }

  const handleCloseConversation = async () => {
    if (window.confirm('Are you sure you want to close this conversation?')) {
      try {
        await axios.patch(`/api/conversations/${conversationId}`, {
          status: 'closed',
        })
        navigate('/inbox')
      } catch (error) {
        console.error('Error closing conversation:', error)
        alert('Failed to close conversation')
      }
    }
  }

  if (loading) {
    return (
      <div className="text-center py-12">
        <div className="inline-block animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary"></div>
      </div>
    )
  }

  if (!conversation) {
    return <div>Conversation not found</div>
  }

  return (
    <div className="flex flex-col h-screen bg-gray-100">
      {/* Header */}
      <div className="bg-white border-b p-4 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            {conversation.contact.display_name || conversation.contact.wa_id}
          </h1>
          <p className="text-sm text-gray-500">{conversation.contact.wa_id}</p>
        </div>
        <button
          onClick={() => navigate('/inbox')}
          className="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300"
        >
          ← Back to Inbox
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {conversation.messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex ${msg.direction === 'out' ? 'justify-end' : 'justify-start'}`}
          >
            <div
              className={`max-w-xs px-4 py-2 rounded-lg ${
                msg.direction === 'out'
                  ? 'bg-primary text-white rounded-br-none'
                  : 'bg-gray-300 text-gray-900 rounded-bl-none'
              }`}
            >
              <p>{msg.content}</p>
              <p className="text-xs opacity-70 mt-1">
                {new Date(msg.created_at).toLocaleTimeString()}
              </p>
            </div>
          </div>
        ))}
      </div>

      {/* Input */}
      <div className="bg-white border-t p-4 space-y-4">
        <form onSubmit={handleSendMessage} className="flex gap-4">
          <input
            type="text"
            value={messageContent}
            onChange={(e) => setMessageContent(e.target.value)}
            placeholder="Type a message..."
            className="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent outline-none"
          />
          <button
            type="submit"
            disabled={sending || !messageContent.trim()}
            className="px-6 py-2 bg-primary text-white rounded-lg hover:bg-accent transition disabled:opacity-50"
          >
            {sending ? 'Sending...' : 'Send'}
          </button>
        </form>

        <div className="flex gap-4">
          <button
            onClick={handleCloseConversation}
            className="px-4 py-2 bg-red-500 text-white rounded-lg hover:bg-red-600 transition"
          >
            Close Conversation
          </button>
          <span className={`px-4 py-2 rounded-lg font-semibold ${
            conversation.status === 'ai_handled'
              ? 'bg-blue-100 text-blue-800'
              : conversation.status === 'escalated'
              ? 'bg-yellow-100 text-yellow-800'
              : 'bg-green-100 text-green-800'
          }`}>
            {conversation.status.replace('_', ' ').toUpperCase()}
          </span>
        </div>
      </div>
    </div>
  )
}
