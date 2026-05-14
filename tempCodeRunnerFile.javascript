import React, { useState, useEffect, useRef } from 'react';
import { 
  Users, 
  MessageSquare, 
  BrainCircuit, 
  Lightbulb, 
  ClipboardList, 
  Search, 
  Plus, 
  BookOpen,
  Send,
  Sparkles,
  CheckCircle2,
  Trash2
} from 'lucide-react';

const App = () => {
  // State Management
  const [activeTab, setActiveTab] = useState('workspace');
  const [messages, setMessages] = useState([
    { id: 1, user: 'System', text: 'Welcome to your collaborative workspace!', type: 'system' },
    { id: 2, user: 'Alex', text: 'Hey team, should we start on the research phase?', type: 'user' }
  ]);
  const [chatInput, setChatInput] = useState('');
  const [tasks, setTasks] = useState([
    { id: 1, text: 'Initial Research', completed: true, owner: 'Alex' },
    { id: 2, text: 'Draft Outline', completed: false, owner: 'Jamie' },
    { id: 3, text: 'Design Prototypes', completed: false, owner: 'Jordan' }
  ]);
  const [aiQuery, setAiQuery] = useState('');
  const [aiResponse, setAiResponse] = useState(null);
  const [isAiLoading, setIsAiLoading] = useState(false);
  const [notes, setNotes] = useState('');

  // API Configuration
  const apiKey = ""; // Runtime provided key

  const callGemini = async (prompt, systemInstruction = "You are an expert academic assistant facilitating student collaboration.") => {
    setIsAiLoading(true);
    try {
      let retries = 0;
      const delays = [1000, 2000, 4000, 8000, 16000];
      
      const payload = {
        contents: [{ parts: [{ text: prompt }] }],
        systemInstruction: { parts: [{ text: systemInstruction }] },
        tools: [{ "google_search": {} }]
      };

      const fetchWithRetry = async () => {
        const response = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent?key=${apiKey}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });

        if (!response.ok) {
          if (retries < 5) {
            await new Promise(res => setTimeout(res, delays[retries]));
            retries++;
            return fetchWithRetry();
          }
          throw new Error('Failed to connect to AI service');
        }
        return response.json();
      };

      const result = await fetchWithRetry();
      const text = result.candidates?.[0]?.content?.parts?.[0]?.text;
      const sources = result.candidates?.[0]?.groundingMetadata?.groundingAttributions?.map(a => ({
        uri: a.web?.uri,
        title: a.web?.title
      }));

      return { text, sources };
    } catch (error) {
      console.error(error);
      return { text: "I encountered an error. Please check your connection and try again.", sources: [] };
    } finally {
      setIsAiLoading(false);
    }
  };

  const handleAiSearch = async () => {
    if (!aiQuery) return;
    const response = await callGemini(aiQuery);
    setAiResponse(response);
  };

  const handleGenerateStudyTools = async () => {
    if (!notes) return;
    const prompt = `Based on these notes, generate 3 study questions with answers and 2 key summaries:\n\n${notes}`;
    const response = await callGemini(prompt, "Generate educational study tools (quizzes/summaries) from the provided text.");
    setAiResponse(response);
  };

  const handleSendMessage = () => {
    if (!chatInput) return;
    const newMessage = { id: Date.now(), user: 'Me', text: chatInput, type: 'user' };
    setMessages([...messages, newMessage]);
    setChatInput('');
  };

  const toggleTask = (id) => {
    setTasks(tasks.map(t => t.id === id ? { ...t, completed: !t.completed } : t));
  };

  const addTask = () => {
    const text = prompt("Enter task description:");
    if (text) {
      setTasks([...tasks, { id: Date.now(), text, completed: false, owner: 'Me' }]);
    }
  };

  return (
    <div className="flex h-screen bg-slate-50 font-sans text-slate-900 overflow-hidden">
      {/* Sidebar Navigation */}
      <aside className="w-20 md:w-64 bg-white border-r border-slate-200 flex flex-col items-center md:items-stretch py-6 px-4">
        <div className="flex items-center gap-3 mb-10 px-2">
          <div className="bg-indigo-600 p-2 rounded-lg text-white">
            <BrainCircuit size={24} />
          </div>
          <span className="hidden md:block font-bold text-xl tracking-tight">Co-Learn AI</span>
        </div>

        <nav className="flex-1 space-y-2">
          {[
            { id: 'workspace', icon: <ClipboardList />, label: 'Workspace' },
            { id: 'ai-assistant', icon: <Search />, label: 'AI Assistant' },
            { id: 'study-tools', icon: <BookOpen />, label: 'Study Lab' },
            { id: 'chat', icon: <MessageSquare />, label: 'Team Chat' }
          ].map((item) => (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center gap-3 px-3 py-3 rounded-xl transition-all ${
                activeTab === item.id 
                  ? 'bg-indigo-50 text-indigo-700 font-semibold' 
                  : 'text-slate-500 hover:bg-slate-50'
              }`}
            >
              {item.icon}
              <span className="hidden md:block">{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="mt-auto p-3 bg-slate-100 rounded-2xl hidden md:block">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-2 uppercase tracking-wider">
            <Users size={14} /> Active Peers
          </div>
          <div className="flex -space-x-2">
            {[1, 2, 3].map(i => (
              <div key={i} className={`w-8 h-8 rounded-full border-2 border-white bg-indigo-${200 + i*100} flex items-center justify-center text-[10px] font-bold text-indigo-800`}>
                {['AL', 'JA', 'JO'][i-1]}
              </div>
            ))}
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="flex-1 overflow-y-auto relative p-6 md:p-10">
        <header className="flex justify-between items-center mb-8">
          <div>
            <h1 className="text-2xl font-bold text-slate-800 capitalize">{activeTab.replace('-', ' ')}</h1>
            <p className="text-slate-500">Global History Project - Group 4</p>
          </div>
          <div className="flex gap-2">
            <button className="p-2 hover:bg-slate-200 rounded-full transition-colors"><Plus /></button>
          </div>
        </header>

        {/* Tab Content: Workspace */}
        {activeTab === 'workspace' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 space-y-6">
              <section className="bg-white p-6 rounded-3xl shadow-sm border border-slate-100">
                <div className="flex justify-between items-center mb-4">
                  <h2 className="text-lg font-semibold flex items-center gap-2">
                    <ClipboardList className="text-indigo-500" size={20} /> Action Items
                  </h2>
                  <button onClick={addTask} className="text-sm font-medium text-indigo-600 hover:text-indigo-700">+ New Task</button>
                </div>
                <div className="space-y-3">
                  {tasks.map(task => (
                    <div key={task.id} className="flex items-center justify-between p-4 rounded-2xl bg-slate-50 border border-slate-100 hover:border-indigo-200 transition-all">
                      <div className="flex items-center gap-3">
                        <button onClick={() => toggleTask(task.id)} className={`${task.completed ? 'text-green-500' : 'text-slate-300'}`}>
                          <CheckCircle2 size={24} />
                        </button>
                        <div>
                          <p className={`font-medium ${task.completed ? 'line-through text-slate-400' : 'text-slate-700'}`}>{task.text}</p>
                          <span className="text-xs text-slate-400">Assigned to: {task.owner}</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>
            
            <aside className="bg-indigo-900 text-white p-6 rounded-3xl shadow-xl">
              <div className="flex items-center gap-2 mb-4">
                <Sparkles className="text-yellow-400" size={20} />
                <h3 className="font-bold">Team Dynamic AI</h3>
              </div>
              <p className="text-indigo-100 text-sm mb-6 leading-relaxed">
                Your team is 66% through the planning phase. Alex is highly active in research. Jamie, could you pick up the remaining outline tasks?
              </p>
              <button className="w-full py-3 bg-white/10 hover:bg-white/20 rounded-xl text-sm font-medium transition-all">
                Analyze Engagement
              </button>
            </aside>
          </div>
        )}

        {/* Tab Content: AI Assistant */}
        {activeTab === 'ai-assistant' && (
          <div className="max-w-4xl mx-auto">
            <div className="relative mb-8">
              <input 
                value={aiQuery}
                onChange={(e) => setAiQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleAiSearch()}
                placeholder="Ask the AI for research, explanations, or data..."
                className="w-full pl-14 pr-32 py-5 bg-white rounded-3xl shadow-md border border-slate-100 focus:ring-4 focus:ring-indigo-100 outline-none transition-all text-lg"
              />
              <Search className="absolute left-6 top-1/2 -translate-y-1/2 text-slate-400" size={24} />
              <button 
                onClick={handleAiSearch}
                disabled={isAiLoading}
                className="absolute right-3 top-1/2 -translate-y-1/2 bg-indigo-600 text-white px-6 py-2.5 rounded-2xl font-semibold hover:bg-indigo-700 disabled:bg-slate-300 transition-all"
              >
                {isAiLoading ? 'Thinking...' : 'Search'}
              </button>
            </div>

            {aiResponse && (
              <div className="bg-white p-8 rounded-3xl shadow-sm border border-slate-100 animate-in fade-in slide-in-from-bottom-4 duration-500">
                <div className="prose prose-slate max-w-none mb-8 whitespace-pre-wrap leading-relaxed text-slate-700">
                  {aiResponse.text}
                </div>
                {aiResponse.sources?.length > 0 && (
                  <div className="pt-6 border-t border-slate-100">
                    <h4 className="text-xs font-bold text-slate-400 uppercase tracking-widest mb-3">Grounding Sources</h4>
                    <div className="flex flex-wrap gap-2">
                      {aiResponse.sources.map((src, i) => (
                        <a key={i} href={src.uri} target="_blank" rel="noopener noreferrer" className="text-xs bg-slate-100 hover:bg-indigo-50 hover:text-indigo-600 text-slate-600 px-3 py-1.5 rounded-full border border-slate-200 transition-colors">
                          {src.title || 'Source'}
                        </a>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
            
            {!aiResponse && !isAiLoading && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-10 opacity-60">
                <button onClick={() => setAiQuery("Explain quantum entanglement to a 10th grader")} className="p-4 bg-white rounded-2xl text-left hover:bg-indigo-50 hover:opacity-100 transition-all">"Explain quantum entanglement..."</button>
                <button onClick={() => setAiQuery("Summarize the causes of the French Revolution")} className="p-4 bg-white rounded-2xl text-left hover:bg-indigo-50 hover:opacity-100 transition-all">"Summarize the French Revolution..."</button>
              </div>
            )}
          </div>
        )}

        {/* Tab Content: Study Lab */}
        {activeTab === 'study-tools' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <section className="space-y-4">
              <h3 className="font-semibold text-slate-600 px-2">Paste Team Notes</h3>
              <textarea 
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Paste your research notes here to generate study tools..."
                className="w-full h-80 p-6 bg-white rounded-3xl shadow-inner border border-slate-200 outline-none focus:ring-2 focus:ring-indigo-500 transition-all resize-none"
              ></textarea>
              <button 
                onClick={handleGenerateStudyTools}
                className="w-full py-4 bg-indigo-600 text-white rounded-2xl font-bold flex items-center justify-center gap-2 hover:bg-indigo-700 transition-all shadow-lg shadow-indigo-200"
              >
                <Lightbulb size={20} /> Generate Quizzes & Flashcards
              </button>
            </section>

            <section className="bg-slate-100/50 rounded-3xl p-6 flex flex-col items-center justify-center text-center border-2 border-dashed border-slate-200">
              {aiResponse && activeTab === 'study-tools' ? (
                <div className="w-full text-left bg-white p-6 rounded-2xl shadow-sm overflow-y-auto max-h-[500px]">
                   <h3 className="font-bold text-indigo-700 mb-4 flex items-center gap-2"><Sparkles size={18}/> AI Generated Content</h3>
                   <div className="whitespace-pre-wrap text-slate-600 leading-relaxed">{aiResponse.text}</div>
                </div>
              ) : (
                <>
                  <div className="bg-white p-4 rounded-full text-slate-300 mb-4">
                    <BookOpen size={48} />
                  </div>
                  <h3 className="font-bold text-slate-400">Your AI Study Set will appear here</h3>
                  <p className="text-slate-400 text-sm px-10">Add notes on the left and click generate to create personalized study material.</p>
                </>
              )}
            </section>
          </div>
        )}

        {/* Tab Content: Chat */}
        {activeTab === 'chat' && (
          <div className="max-w-4xl mx-auto flex flex-col h-[calc(100vh-180px)]">
            <div className="flex-1 overflow-y-auto space-y-4 mb-4 pr-2 custom-scrollbar">
              {messages.map((msg) => (
                <div key={msg.id} className={`flex flex-col ${msg.user === 'Me' ? 'items-end' : 'items-start'}`}>
                  <div className={`max-w-[80%] px-5 py-3 rounded-2xl shadow-sm text-sm ${
                    msg.type === 'system' 
                      ? 'bg-slate-100 text-slate-500 italic w-full text-center' 
                      : msg.user === 'Me' 
                        ? 'bg-indigo-600 text-white rounded-br-none' 
                        : 'bg-white text-slate-700 rounded-bl-none border border-slate-100'
                  }`}>
                    {msg.type !== 'system' && <span className="block font-bold text-[10px] mb-1 uppercase opacity-70">{msg.user}</span>}
                    {msg.text}
                  </div>
                </div>
              ))}
            </div>
            
            <div className="bg-white p-3 rounded-3xl shadow-lg border border-slate-200 flex items-center gap-2">
              <input 
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
                placeholder="Message the team..."
                className="flex-1 bg-transparent border-none outline-none px-4 py-2"
              />
              <button onClick={handleSendMessage} className="bg-indigo-600 p-3 rounded-2xl text-white hover:bg-indigo-700 transition-all">
                <Send size={20} />
              </button>
            </div>
          </div>
        )}
      </main>

      <style>{`
        .custom-scrollbar::-webkit-scrollbar { width: 4px; }
        .custom-scrollbar::-webkit-scrollbar-track { background: transparent; }
        .custom-scrollbar::-webkit-scrollbar-thumb { background: #e2e8f0; border-radius: 10px; }
      `}</style>
    </div>
  );
};

export default App;