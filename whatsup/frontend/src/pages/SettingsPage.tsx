import { useState, useEffect } from 'react'
import axios from 'axios'
import { useAuth } from '../hooks/useAuth'

interface Agent {
  id: string
  name: string
  email: string
  is_available: boolean
}

export default function SettingsPage() {
  const { tenantId, agentId } = useAuth()
  const [agents, setAgents] = useState<Agent[]>([])
  const [loading, setLoading] = useState(true)
  const [newAgentName, setNewAgentName] = useState('')
  const [newAgentEmail, setNewAgentEmail] = useState('')
  const [adding, setAdding] = useState(false)

  useEffect(() => {
    fetchAgents()
  }, [])

  const fetchAgents = async () => {
    try {
      const response = await axios.get('/api/agents')
      setAgents(response.data)
    } catch (error) {
      console.error('Error fetching agents:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleAddAgent = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newAgentName.trim() || !newAgentEmail.trim()) return

    setAdding(true)
    try {
      await axios.post('/api/agents', {
        name: newAgentName,
        email: newAgentEmail,
      })

      setNewAgentName('')
      setNewAgentEmail('')
      fetchAgents()
    } catch (error) {
      console.error('Error adding agent:', error)
      alert('Failed to add agent')
    } finally {
      setAdding(false)
    }
  }

  const toggleAgentAvailability = async (agent: Agent) => {
    try {
      await axios.patch(`/api/agents/${agent.id}`, {
        is_available: !agent.is_available,
      })
      fetchAgents()
    } catch (error) {
      console.error('Error updating agent:', error)
      alert('Failed to update agent')
    }
  }

  const deleteAgent = async (agentId: string) => {
    if (window.confirm('Are you sure you want to delete this agent?')) {
      try {
        await axios.delete(`/api/agents/${agentId}`)
        fetchAgents()
      } catch (error) {
        console.error('Error deleting agent:', error)
        alert('Failed to delete agent')
      }
    }
  }

  return (
    <div>
      <h1 className="text-3xl font-bold text-gray-900 mb-8">Settings</h1>

      {/* Tenant Info */}
      <div className="bg-white rounded-lg shadow p-6 mb-8">
        <h2 className="text-xl font-semibold text-gray-900 mb-4">Tenant Information</h2>
        <div className="space-y-2">
          <p className="text-gray-700">
            <span className="font-semibold">Tenant ID:</span> {tenantId}
          </p>
          <p className="text-gray-700">
            <span className="font-semibold">Your Agent ID:</span> {agentId}
          </p>
        </div>
      </div>

      {/* Manage Agents */}
      <div className="bg-white rounded-lg shadow p-6">
        <h2 className="text-xl font-semibold text-gray-900 mb-4">Manage Agents</h2>

        {/* Add Agent Form */}
        <form onSubmit={handleAddAgent} className="mb-8 p-4 bg-gray-50 rounded-lg">
          <h3 className="font-semibold text-gray-900 mb-4">Add New Agent</h3>
          <div className="grid grid-cols-3 gap-4">
            <input
              type="text"
              value={newAgentName}
              onChange={(e) => setNewAgentName(e.target.value)}
              placeholder="Agent name"
              className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent outline-none"
            />
            <input
              type="email"
              value={newAgentEmail}
              onChange={(e) => setNewAgentEmail(e.target.value)}
              placeholder="Agent email"
              className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent outline-none"
            />
            <button
              type="submit"
              disabled={adding}
              className="px-4 py-2 bg-primary text-white rounded-lg hover:bg-accent transition disabled:opacity-50"
            >
              {adding ? 'Adding...' : 'Add Agent'}
            </button>
          </div>
        </form>

        {/* Agents List */}
        {loading ? (
          <div className="text-center py-8">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-primary"></div>
          </div>
        ) : agents.length === 0 ? (
          <p className="text-gray-500">No agents found</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-gray-50 border-b">
                <tr>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-gray-900">Name</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-gray-900">Email</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-gray-900">Status</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-gray-900">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {agents.map((agent) => (
                  <tr key={agent.id}>
                    <td className="px-4 py-3 text-gray-900">{agent.name}</td>
                    <td className="px-4 py-3 text-gray-700">{agent.email}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-semibold ${
                          agent.is_available
                            ? 'bg-green-100 text-green-800'
                            : 'bg-gray-100 text-gray-800'
                        }`}
                      >
                        {agent.is_available ? 'Available' : 'Unavailable'}
                      </span>
                    </td>
                    <td className="px-4 py-3 space-x-2">
                      <button
                        onClick={() => toggleAgentAvailability(agent)}
                        className="px-3 py-1 bg-blue-100 text-blue-800 rounded hover:bg-blue-200 transition"
                      >
                        {agent.is_available ? 'Unavailable' : 'Available'}
                      </button>
                      {agent.id !== agentId && (
                        <button
                          onClick={() => deleteAgent(agent.id)}
                          className="px-3 py-1 bg-red-100 text-red-800 rounded hover:bg-red-200 transition"
                        >
                          Delete
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
