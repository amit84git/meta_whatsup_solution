import React, { createContext, useContext, useState, useEffect } from 'react'
import axios from 'axios'

interface AuthContextType {
  isAuthenticated: boolean
  token: string | null
  tenantId: string | null
  agentId: string | null
  login: (tenantId: string, email: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(false)
  const [token, setToken] = useState<string | null>(null)
  const [tenantId, setTenantId] = useState<string | null>(null)
  const [agentId, setAgentId] = useState<string | null>(null)

  // Load from localStorage on mount
  useEffect(() => {
    const savedToken = localStorage.getItem('auth_token')
    const savedTenantId = localStorage.getItem('tenant_id')
    const savedAgentId = localStorage.getItem('agent_id')

    if (savedToken && savedTenantId) {
      setToken(savedToken)
      setTenantId(savedTenantId)
      setAgentId(savedAgentId)
      setIsAuthenticated(true)

      // Set default auth header
      axios.defaults.headers.common['Authorization'] = `Bearer ${savedToken}`
    }
  }, [])

  const login = async (tenantId: string, email: string, password: string) => {
    try {
      const response = await axios.post('/api/auth/login', {
        tenant_id: tenantId,
        email,
        password,
      })

      const { access_token, token_type, agent_id } = response.data

      // Store in localStorage
      localStorage.setItem('auth_token', access_token)
      localStorage.setItem('tenant_id', tenantId)
      localStorage.setItem('agent_id', agent_id)

      // Set state
      setToken(access_token)
      setTenantId(tenantId)
      setAgentId(agent_id)
      setIsAuthenticated(true)

      // Set default auth header
      axios.defaults.headers.common['Authorization'] = `${token_type} ${access_token}`
    } catch (error) {
      setIsAuthenticated(false)
      throw error
    }
  }

  const logout = () => {
    localStorage.removeItem('auth_token')
    localStorage.removeItem('tenant_id')
    localStorage.removeItem('agent_id')
    setToken(null)
    setTenantId(null)
    setAgentId(null)
    setIsAuthenticated(false)
    delete axios.defaults.headers.common['Authorization']
  }

  return (
    <AuthContext.Provider value={{ isAuthenticated, token, tenantId, agentId, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider')
  }
  return context
}
