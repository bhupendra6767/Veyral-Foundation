import { Server, Users, MessageSquare, Bell, Calendar, Download, Ticket, BarChart3, ShieldCheck, Activity, BrainCircuit, Rss, Layers, Zap, Command, HeartPulse, LineChart, DatabaseZap, Workflow, Network, CheckCircle2, Rocket, Settings, CheckSquare } from 'lucide-react';

export default function App() {
  return (
    <div className="min-h-screen bg-slate-900 text-slate-200 p-8 font-sans selection:bg-indigo-500/30">
      <div className="max-w-4xl mx-auto space-y-12">
        <header className="space-y-4">
          <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 text-sm font-medium">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2 w-2 bg-indigo-500"></span>
            </span>
            <span>Phase 9 Complete</span>
          </div>
          <h1 className="text-4xl md:text-5xl font-bold text-white tracking-tight">Veyra Enterprise Release Candidate 1</h1>
          <p className="text-lg text-slate-400 max-w-2xl leading-relaxed">
            The Veyra Enterprise Release Candidate & Final Integration (Phase 9) has been deployed. All subsystems (Foundation, Security, Community, Support, Content, Operations, and Production) are now unified into a single, cohesive enterprise platform.
          </p>
        </header>

        <section className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bg-slate-800/50 border border-slate-700/50 rounded-xl p-6 space-y-4">
            <div className="flex items-center space-x-3 text-white">
              <div className="p-2 bg-blue-500/10 rounded-lg">
                <Rocket className="w-5 h-5 text-blue-400" />
              </div>
              <h3 className="font-semibold text-lg">Unified Founder Dashboard</h3>
            </div>
            <p className="text-slate-400 text-sm leading-relaxed">
              Provides a single enterprise dashboard displaying Bot Status, System Health, Security, Operations, and Performance at a glance.
            </p>
          </div>

          <div className="bg-slate-800/50 border border-slate-700/50 rounded-xl p-6 space-y-4">
            <div className="flex items-center space-x-3 text-white">
              <div className="p-2 bg-emerald-500/10 rounded-lg">
                <Settings className="w-5 h-5 text-emerald-400" />
              </div>
              <h3 className="font-semibold text-lg">Setup Wizard & Configuration</h3>
            </div>
            <p className="text-slate-400 text-sm leading-relaxed">
              An interactive Setup Wizard automatically provisions roles, channels, and enterprise categories securely storing them in SQLite.
            </p>
          </div>

          <div className="bg-slate-800/50 border border-slate-700/50 rounded-xl p-6 space-y-4">
            <div className="flex items-center space-x-3 text-white">
              <div className="p-2 bg-amber-500/10 rounded-lg">
                <CheckSquare className="w-5 h-5 text-amber-400" />
              </div>
              <h3 className="font-semibold text-lg">Deployment Validator</h3>
            </div>
            <p className="text-slate-400 text-sm leading-relaxed">
              Rigorous pre-flight validation automatically checks SQLite sanity, environment variables, dependencies, and permissions before booting.
            </p>
          </div>

          <div className="bg-slate-800/50 border border-slate-700/50 rounded-xl p-6 space-y-4">
            <div className="flex items-center space-x-3 text-white">
              <div className="p-2 bg-purple-500/10 rounded-lg">
                <ShieldCheck className="w-5 h-5 text-purple-400" />
              </div>
              <h3 className="font-semibold text-lg">Backup & Restore Engine</h3>
            </div>
            <p className="text-slate-400 text-sm leading-relaxed">
              Robust backup systems to export and import guild configurations into serializable JSON formats to prevent data loss.
            </p>
          </div>
        </section>

        <section className="bg-slate-900 border border-slate-800 rounded-xl p-6">
          <h2 className="text-xl font-semibold text-white mb-4">Export Instructions</h2>
          <div className="space-y-4 text-slate-300 text-sm leading-relaxed">
            <p>1. Open the project options menu (top left) and click <strong>Export ZIP</strong> or connect to GitHub.</p>
            <p>2. Extract the ZIP locally. The bot files are now in the root of the project.</p>
            <p>3. Upload the contents of the project root to DisCloud or KataBump Python Hosting.</p>
            <p>4. Start the bot directly using <code className="px-1.5 py-0.5 bg-slate-800 rounded text-indigo-300">python main.py</code>.</p>
            <p>5. Ensure your <code className="px-1.5 py-0.5 bg-slate-800 rounded text-indigo-300">DISCORD_TOKEN</code> is set securely in your environment variables.</p>
          </div>
        </section>
      </div>
    </div>
  );
}
