# Solar Chimney Simulator, frontend

Website for our CS381 project. It shows how much power a solar chimney plant would make in Suez, Ismailia, Port Said and Sinai, with a map, a data table, charts, a 3D model and live sensors.

All the numbers come from the backend, which is in its own folder, `backend`. Start that one first or the pages will be empty.

## What you need

Node 20.19 or newer. It uses React, Vite, Tailwind, Leaflet, Recharts and Three.js.

## How to run it

```bash
npm install
npm run dev
```

Then open http://localhost:5173

If the backend is on another address, make a `.env.local` file here with `SCPP_API_URL=http://address:port` (default is http://127.0.0.1:5000).

Other commands: `npm test`, `npm run lint`, `npm run build`.

## Folders

Everything is in `src`:

- `features` one folder for each page (map, data, charts, chimney, operations)
- `api` calls to the backend
- `components` shared inputs and messages
- `app` routes, header and page state
- `lib` small helpers
