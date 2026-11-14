import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import App from './App';
import { loadRuntimeConfig } from './lib/api';
import './styles.css';
import './floor.css';
import './site.css';

// The API address is settled before the first render, so no page ever sees it change.
loadRuntimeConfig().finally(() => {
  createRoot(document.getElementById('root')).render(
    <StrictMode>
      <App />
    </StrictMode>
  );
});
