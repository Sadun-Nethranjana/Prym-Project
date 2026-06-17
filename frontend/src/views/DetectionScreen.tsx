import { useState, useEffect } from 'react';

export default function RestoredDashboard() {
  const [currentDefectCount, setCurrentDefectCount] = useState<number>(0);
  const [statusMessage, setStatusMessage] = useState('System Online');

  useEffect(() => {
    const socket = new WebSocket(`ws://${window.location.hostname}:8000/ws/ui`);
    socket.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.type === 'count') {
        setCurrentDefectCount(msg.value);
      }
    };
    socket.onclose = () => setStatusMessage('Disconnected');
    return () => socket.close();
  }, []);

  return (
    <div className="p-6 max-w-6xl mx-auto font-sans bg-slate-50 min-h-screen text-slate-800">
      <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm mb-6 flex justify-between items-center">
        <h2 className="text-xl font-bold text-slate-800 tracking-tight">HE-Vision Live Console</h2>
        <span className="text-xs px-3 py-1 rounded-full font-bold border bg-emerald-50 text-emerald-700 border-emerald-200">
          ● {statusMessage}
        </span>
      </div>

      <div className="flex flex-col md:flex-row gap-6 items-start w-full">
        {/* VIDEO FEED */}
        <div className="flex-1 w-full bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
          <div className="bg-slate-900 px-4 py-3 text-xs font-bold text-slate-400 border-b border-slate-800 flex justify-between items-center">
            <span>Video Capture</span>
            <span className="text-red-400 font-mono animate-pulse">● LIVE</span>
          </div>
          <div className="bg-slate-950 aspect-video flex items-center justify-center">
            <img src="http://127.0.0.1:8000/video_feed" alt="Stream" className="w-full h-auto object-contain" />
          </div>
        </div>

        {/* METRICS */}
        <div className="w-full md:w-80 bg-white p-6 rounded-2xl border border-slate-200 shadow-sm text-center flex flex-col justify-center min-h-[320px]">
          <h3 className="text-xs font-bold text-slate-400 uppercase tracking-widest mb-2">Defects</h3>
          <div className="text-8xl font-black text-red-600 my-2">{currentDefectCount}</div>
          <div className="mt-6 bg-blue-50 text-blue-700 border border-blue-100 text-xs px-4 py-2.5 rounded-xl font-semibold">
            Automated Tracking Active
          </div>
        </div>
      </div>
    </div>
  );
}
