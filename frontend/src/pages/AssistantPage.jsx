import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Bot, Send, Plus, Trash2, MessageSquare, Sparkles, ShieldAlert } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useToast } from '../context/AppContext';

function renderSimpleMarkdown(text) {
  return text.split('\n').map((line, i) => {
    const trimmed = line.trim();
    if (!trimmed) return <div key={i} className="h-2" />;
    const isBullet = trimmed.startsWith('- ');
    const content = isBullet ? trimmed.slice(2) : trimmed;
    const html = content
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/_(.+?)_/g, '<em class="opacity-80">$1</em>');
    return isBullet ? (
      <div key={i} className="flex gap-2 pl-1">
        <span className="text-emerald-500">•</span>
        <span dangerouslySetInnerHTML={{ __html: html }} />
      </div>
    ) : (
      <p key={i} dangerouslySetInnerHTML={{ __html: html }} />
    );
  });
}

export function AssistantPage() {
  const { toast } = useToast();
  const [status, setStatus] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const endRef = useRef(null);

  const loadConversations = useCallback(async () => {
    const { data } = await api.get('/assistant/conversations');
    setConversations(data);
  }, []);

  useEffect(() => {
    api.get('/assistant/status').then(({ data }) => setStatus(data)).catch(() => {});
    loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const selectConversation = async (id) => {
    setActiveId(id);
    try {
      const { data } = await api.get(`/assistant/conversations/${id}/messages`);
      setMessages(data);
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const newChat = () => {
    setActiveId(null);
    setMessages([]);
    setInput('');
  };

  const deleteConv = async (e, id) => {
    e.stopPropagation();
    await api.delete(`/assistant/conversations/${id}`);
    if (activeId === id) newChat();
    loadConversations();
  };

  const sendMessage = async (textOverride) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    setSending(true);
    setInput('');
    const tempUser = { id: `tmp-${Date.now()}`, role: 'user', content: text };
    setMessages((prev) => [...prev, tempUser]);
    try {
      const { data } = await api.post('/assistant/chat', {
        message: text,
        conversation_id: activeId,
      });
      setActiveId(data.conversation_id);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUser.id),
        data.user_message,
        data.assistant_message,
      ]);
      loadConversations();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempUser.id));
      toast(extractErrorMessage(err, 'Assistant is temporarily unavailable.'), 'error');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="h-[calc(100vh-8rem)] flex flex-col lg:flex-row gap-4">
      {/* Sidebar History */}
      <div className="card w-full lg:w-64 shrink-0 flex flex-col overflow-hidden max-h-48 lg:max-h-none">
        <div className="p-3 border-b border-slate-100 dark:border-[#242e3b]">
          <button onClick={newChat} className="btn-primary w-full text-xs py-2">
            <Plus className="h-3.5 w-3.5" /> New Conversation
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-400 p-3 text-center">No chat history yet</p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => selectConversation(c.id)}
                className={`group flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-xs cursor-pointer transition-colors ${
                  activeId === c.id
                    ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300 font-medium'
                    : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                }`}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-60" />
                  <span className="truncate">{c.title}</span>
                </div>
                <button
                  onClick={(e) => deleteConv(e, c.id)}
                  className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-rose-500"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Chat Area */}
      <div className="card flex-1 flex flex-col overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 dark:border-[#242e3b] flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-emerald-50 dark:bg-emerald-500/15 flex items-center justify-center">
              <Bot className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            </div>
            <div>
              <h1 className="text-sm font-semibold text-slate-900 dark:text-white">AI Financial Assistant</h1>
              <p className="text-[11px] text-slate-500">
                Grounded strictly in your verified backend database calculations
              </p>
            </div>
          </div>
          {status && (
            <span className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
              status.llm_configured
                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
            }`}>
              {status.llm_configured ? `LLM: ${status.provider}` : 'Deterministic Mode'}
            </span>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-xl mx-auto">
              <div className="h-12 w-12 rounded-2xl bg-emerald-50 dark:bg-emerald-500/10 flex items-center justify-center mb-3">
                <Sparkles className="h-6 w-6 text-emerald-600 dark:text-emerald-400" />
              </div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">
                Ask anything about your money
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 mb-5">
                All numbers are calculated by deterministic backend queries — the assistant never invents balances or transactions.
              </p>
              <div className="flex flex-wrap justify-center gap-2">
                {(status?.suggested_questions || []).map((q) => (
                  <button
                    key={q}
                    onClick={() => sendMessage(q)}
                    className="btn-secondary text-xs py-1.5 px-3 rounded-full"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed space-y-1.5 ${
                    m.role === 'user'
                      ? 'bg-emerald-600 text-white rounded-br-sm'
                      : 'bg-slate-100 dark:bg-[#1f2732] text-slate-800 dark:text-slate-100 rounded-bl-sm'
                  }`}
                >
                  {m.role === 'user' ? m.content : renderSimpleMarkdown(m.content)}
                </div>
              </div>
            ))
          )}
          {sending && (
            <div className="flex justify-start">
              <div className="bg-slate-100 dark:bg-[#1f2732] rounded-2xl px-4 py-3 text-xs text-slate-500 animate-pulse">
                Analyzing your financial records...
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <div className="p-3 border-t border-slate-100 dark:border-[#242e3b]">
          <form
            onSubmit={(e) => { e.preventDefault(); sendMessage(); }}
            className="flex gap-2"
          >
            <input
              className="input flex-1"
              placeholder="Ask e.g. 'How much did I spend this month?'..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={sending}
            />
            <button type="submit" className="btn-primary px-4" disabled={sending || !input.trim()}>
              <Send className="h-4 w-4" />
            </button>
          </form>
          <div className="flex items-center gap-1.5 mt-2 text-[10px] text-slate-400">
            <ShieldAlert className="h-3 w-3" />
            <span>Responses are educational budgeting suggestions, not certified financial advice.</span>
          </div>
        </div>
      </div>
    </div>
  );
}
