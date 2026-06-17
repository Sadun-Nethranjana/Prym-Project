// jsx runtime handles React import automatically; no top-level React name required

interface Props {
  onChoose: (section: "glue" | "cutting" | "finished") => void;
  onLogout: () => void;
  message?: string;
}

export function SectionSelect({ onChoose, onLogout, message }: Props) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-grid p-6">
      <div className="w-full max-w-2xl bg-white p-8 rounded-lg shadow">
        <h2 className="text-2xl font-bold mb-4">Select Work Area</h2>
        <p className="mb-6 text-gray-600">Choose the production area you are operating.</p>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <button
            onClick={() => onChoose("glue")}
            className="py-6 px-4 rounded-lg bg-green-600 text-white font-semibold hover:bg-green-700"
          >
            Glue Machine
          </button>

          <button
            onClick={() => onChoose("cutting")}
            className="py-6 px-4 rounded-lg bg-gray-100 text-gray-800 font-semibold hover:bg-gray-200"
          >
            Cutting (Future)
          </button>

          <button
            onClick={() => onChoose("finished")}
            className="py-6 px-4 rounded-lg bg-gray-100 text-gray-800 font-semibold hover:bg-gray-200"
          >
            Finished (Future)
          </button>
        </div>

        <div className="mt-6">
          {message && (
            <div className="mb-4 p-3 rounded-md bg-yellow-50 border border-yellow-200 text-sm text-yellow-800">
              {message}
            </div>
          )}
          <button onClick={onLogout} className="text-sm text-red-500">Log out</button>
        </div>
      </div>
    </div>
  );
}
