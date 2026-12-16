import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import './index.css';
import { App, type PageData } from './App';

const el = document.getElementById('root');
const raw = document.getElementById('page-data')?.textContent;
if (el && raw) {
  const data = JSON.parse(raw) as PageData;
  createRoot(el).render(
    <StrictMode>
      <App data={data} />
    </StrictMode>,
  );
}
