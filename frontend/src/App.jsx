import React, { useState } from 'react'
import { GraduationCap, MessageSquare, Settings } from 'lucide-react'
import ChatView from './components/ChatView.jsx'
import AdminPanel from './components/AdminPanel.jsx'

export default function App() {
  const [tab, setTab] = useState('chat') // 'chat' | 'admin'

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-slate-200">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white flex items-center justify-center shadow-sm">
              <GraduationCap className="w-5 h-5" />
            </div>
            <div className="leading-tight">
              <h1 className="text-sm sm:text-base font-bold text-slate-900">CampusQuery</h1>
              <p className="text-[11px] text-slate-500 hidden sm:block">
                Document-Grounded College Assistant
              </p>
            </div>
          </div>

          <nav className="flex items-center bg-slate-100 p-1 rounded-xl gap-1">
            <NavTab
              active={tab === 'chat'}
              onClick={() => setTab('chat')}
              icon={<MessageSquare className="w-3.5 h-3.5" />}
              label="Ask a Question"
            />
            <NavTab
              active={tab === 'admin'}
              onClick={() => setTab('admin')}
              icon={<Settings className="w-3.5 h-3.5" />}
              label="Admin"
            />
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-5">
        {tab === 'chat' ? <ChatView /> : <AdminPanel />}
      </main>
    </div>
  )
}

function NavTab({ active, onClick, icon, label }) {
  return (
    <button
      onClick={onClick}
      className={`px-3 py-1.5 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 transition cursor-pointer ${
        active ? 'bg-white text-indigo-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
      }`}
    >
      {icon}
      <span className="hidden sm:inline">{label}</span>
    </button>
  )
}
