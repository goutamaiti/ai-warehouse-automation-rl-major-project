import { createRoot } from 'react-dom/client';
import '@fontsource-variable/source-sans-3';

import App from './App';
import './styles.css';

// Signs in the 3D scene are painted once, so their typeface has to be there first.
document.fonts.load("600 20px 'Source Sans 3 Variable'").catch(() => {}).finally(() => {
  createRoot(document.getElementById('root')).render(<App />);
});
