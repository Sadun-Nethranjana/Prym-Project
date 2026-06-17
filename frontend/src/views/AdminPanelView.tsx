import React, { useState, useEffect } from 'react';

interface Props {
  email: string;
  columns: string[];
  rows: any[];
  total: number;
  reconnecting?: boolean;
  flashKeys: Set<string>;
  onApply: (startDate: string | undefined, endDate: string | undefined) => void;
  onLogout: () => void;
}

export function AdminPanelView({ 
  email, 
  columns, 
  rows, 
  total,
  onLogout, 
  onApply 
}: Props) {
  // use `email` in a no-op to satisfy strict TS checks when it's unused elsewhere
  void email;
  // State to track which sidebar tab is selected
  const [activeTab, setActiveTab] = useState<'sap' | 'worker'>('sap');
  
  // Form input states
  const [workerName, setWorkerName] = useState('');
  const [workerEmail, setWorkerEmail] = useState('');
  const [message, setMessage] = useState('');
  const [workers, setWorkers] = useState<{ name: string; email: string; role: string }[]>([]);
  const [workersError, setWorkersError] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const fetchWorkers = async () => {
    setWorkersError('');
    try {
      const response = await fetch('/api/admin/workers');
      const data = await response.json();

      if (data.status === 'ok') {
        setWorkers(data.workers ?? []);
      } else {
        setWorkersError(data.message || 'Unable to load worker list.');
      }
    } catch (error) {
      setWorkersError('Failed to load worker list.');
    }
  };

  // Load production data and worker list on mount
  useEffect(() => {
    onApply(undefined, undefined);
    fetchWorkers();
  }, [onApply]);

  // Handle submitting the new member form
  const handleAddWorker = async (e: React.FormEvent) => {
    e.preventDefault();
    setMessage('');

    try {
      const response = await fetch('/api/admin/add-worker', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: workerName, email: workerEmail }),
      });
      const data = await response.json();
      
      if (data.status === 'success') {
        setMessage('✅ Worker added successfully!');
        setWorkerName('');
        setWorkerEmail('');
        fetchWorkers();
      } else {
        setMessage(`❌ Error: ${data.message}`);
      }
    } catch (error) {
      setMessage('❌ Failed to connect to server');
    }
  };
  return (
    <div className="flex h-screen bg-blue-50">
      
      {/* LEFT SIDEBAR */}
      <div className="w-64 bg-slate-800 border-r border-slate-700 flex flex-col text-white">
        <div className="p-4 border-b border-slate-700 font-bold text-lg">
          Admin Portal
        </div>
        <nav className="flex-1 p-4 space-y-2">
          <button 
            onClick={() => setActiveTab('sap')}
            className={`w-full text-left px-4 py-3 rounded-md font-medium transition-all ${
              activeTab === 'sap' 
                ? 'bg-blue-600 text-white shadow-lg' 
                : 'text-gray-300 hover:bg-slate-700'
            }`}
          >
            📊 Production Data
          </button>
          <button 
            onClick={() => setActiveTab('worker')}
            className={`w-full text-left px-4 py-3 rounded-md font-medium transition-all ${
              activeTab === 'worker' 
                ? 'bg-blue-600 text-white shadow-lg' 
                : 'text-gray-300 hover:bg-slate-700'
            }`}
          >
            👤 Worker Database
          </button>
        </nav>
        <div className="p-4 border-t border-slate-700">
          <button
            onClick={onLogout}
            className="w-full text-sm text-red-400 hover:text-red-300 font-medium"
          >
            Log out
          </button>
        </div>
      </div>

      {/* MAIN DISPLAY AREA */}
      <div className="flex-1 flex flex-col overflow-hidden">
        
        {/* Header bar */}
        <header className="bg-white border-b border-gray-300 px-6 py-4 shadow-sm">
          <h1 className="text-2xl font-bold text-gray-800">
            {activeTab === 'sap' ? 'Production Dashboard' : 'Worker Management'}
          </h1>
        </header>

        {/* Dynamic Content Panel */}
        <main className="flex-1 overflow-x-hidden overflow-y-auto p-8 bg-blue-50">
          
          {activeTab === 'sap' ? (
            <div className="bg-white p-8 rounded-lg shadow-md border border-gray-300">
              <div className="mb-6">
                <h3 className="text-xl font-semibold mb-4 text-gray-800">Production Data Sheet</h3>
                <div className="flex gap-4 mb-4">
                  <input 
                    type="date" 
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="border-2 border-gray-300 rounded-md px-4 py-2 focus:outline-none focus:border-blue-500"
                    placeholder="Start date"
                  />
                  <input 
                    type="date" 
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="border-2 border-gray-300 rounded-md px-4 py-2 focus:outline-none focus:border-blue-500"
                    placeholder="End date"
                  />
                  <button
                    onClick={() => onApply(startDate || undefined, endDate || undefined)}
                    className="bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2 px-4 rounded-md transition-colors"
                  >
                    Filter
                  </button>
                </div>
              </div>
              
              {columns.length > 0 && rows.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse">
                    <thead>
                      <tr className="bg-gray-100 border-b-2 border-gray-300">
                        {columns.map((col) => (
                          <th key={col} className="px-4 py-3 text-left text-sm font-semibold text-gray-700">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((row, idx) => (
                        <tr key={idx} className="border-b border-gray-200 hover:bg-blue-50">
                          {columns.map((col) => (
                            <td key={`${idx}-${col}`} className="px-4 py-3 text-sm text-gray-800">
                              {String(row[col] || '-')}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-4 text-xs text-gray-500">Showing {rows.length} of {total} records</p>
                </div>
              ) : (
                <p className="text-gray-600">No data available. Try adjusting the date filters.</p>
              )}
            </div>
          ) : (
            /* WORKER DATABASE FORM */
            <div className="max-w-lg mx-auto bg-white p-8 rounded-lg shadow-md border border-gray-300">
              <h3 className="text-2xl font-bold mb-2 text-gray-800">Add New Team Member</h3>
              <p className="text-gray-600 text-sm mb-6">Register a new worker to the system</p>
              
              {message && (
                <div className={`mb-4 p-3 rounded-md text-sm font-medium ${
                  message.includes('✅') 
                    ? 'bg-green-100 text-green-800 border border-green-300' 
                    : 'bg-red-100 text-red-800 border border-red-300'
                }`}>
                  {message}
                </div>
              )}
              
              <form onSubmit={handleAddWorker} className="space-y-5">
                <div>
                  <label className="block text-sm font-semibold text-gray-700 mb-2">Full Name</label>
                  <input 
                    type="text" 
                    value={workerName}
                    onChange={(e) => setWorkerName(e.target.value)}
                    required
                    className="w-full border-2 border-gray-300 rounded-md px-4 py-2 focus:outline-none focus:border-blue-500 focus:bg-blue-50"
                    placeholder="John Doe"
                  />
                </div>
                <div>
                  <label className="block text-sm font-semibold text-gray-700 mb-2">Email Address</label>
                  <input 
                    type="email" 
                    value={workerEmail}
                    onChange={(e) => setWorkerEmail(e.target.value)}
                    required
                    className="w-full border-2 border-gray-300 rounded-md px-4 py-2 focus:outline-none focus:border-blue-500 focus:bg-blue-50"
                    placeholder="worker@prym.local"
                  />
                </div>
                <button 
                  type="submit"
                  className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-3 rounded-md transition-colors shadow-md"
                >
                  Save Member Account
                </button>
              </form>

              <div className="mt-8">
                <h4 className="text-lg font-semibold text-gray-800 mb-4">Registered workers</h4>
                {workersError && (
                  <p className="mb-4 text-sm text-red-700">{workersError}</p>
                )}
                {workers.length > 0 ? (
                  <div className="overflow-x-auto border border-gray-200 rounded-lg">
                    <table className="min-w-full divide-y divide-gray-200">
                      <thead className="bg-gray-50">
                        <tr>
                          <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Name</th>
                          <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Email</th>
                          <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Role</th>
                        </tr>
                      </thead>
                      <tbody className="bg-white divide-y divide-gray-200">
                        {workers.map((worker) => (
                          <tr key={worker.email} className="hover:bg-blue-50">
                            <td className="px-4 py-3 text-sm text-gray-700">{worker.name}</td>
                            <td className="px-4 py-3 text-sm text-gray-700">{worker.email}</td>
                            <td className="px-4 py-3 text-sm text-gray-700">{worker.role}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-gray-600">No workers are currently registered.</p>
                )}
              </div>
            </div>
          )}

        </main>
      </div>

    </div>
  );
}
