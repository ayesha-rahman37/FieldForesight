import api from '../../api/client';

export type Section = { id: string; title: string; body: string; diagram?: string[] };
export type Contributor = { name: string; role: string; image_url: string | null; contact_email: string | null };
export type Content = { sections: Section[]; contributors: Contributor[] };
export type Settings = { enabled: boolean; starts_at: string | null; ends_at: string | null };
export type AdminState = { revision: number; settings: Settings; draft: Content | null; published: Content | null };
export const endpoint = '/api/docs-module';
export { api };

export const pitch: Section[] = [
  { id: 'problem', title: 'Problem', body: 'Farmers often have to plan a season with district yield reports, weather updates and market information scattered across different sources.' },
  { id: 'solution', title: 'Solution', body: 'Select a crop, district and season; review the estimate and its evidence; use your own quote and costs to calculate profit and save a private plan.' },
  { id: 'overview', title: 'Product overview', body: 'FieldForesight is a Bangladesh farm-planning prototype. The primary workflow is a district yield estimate, a dated weather and price check, and a private farm plan.' },
  { id: 'why-now', title: 'Why now', body: 'Published district records and official bulletins can be brought together in a Bangla-first workflow. Better access to the information does not remove forecast uncertainty.' },
  { id: 'opportunity', title: 'Market opportunity', body: 'Initial users are Bangladeshi growers, cooperatives and agricultural extension teams. Market size and willingness to pay are not yet validated.' },
  { id: 'business-model', title: 'Business model', body: 'A proposed path is free farmer access with optional paid organizational support. This is a hypothesis, not current revenue.' },
  { id: 'traction', title: 'Traction', body: 'The deployed prototype covers district-level estimates across six crops. Farm adoption and on-farm impact have not been independently measured.' },
  { id: 'competition', title: 'Competition and advantage', body: 'Weather portals, market bulletins and standalone calculators each solve part of the problem. FieldForesight connects them without treating a published retail price as a farmgate quote.' },
  { id: 'go-to-market', title: 'Go-to-market', body: 'Start with extension partners and cooperatives; watch farmers complete the forecast-to-plan workflow before expanding.' },
  { id: 'vision', title: 'Vision and roadmap', body: 'Near term: validate the workflow with growers. Next: measure forecast and advice performance by crop and district. Longer term: extend coverage only when data quality is sufficient.' },
];
export const details: Section[] = [
  { id: 'feature-matrix', title: 'Current and planned features', body: 'Available: consistent district seasonal estimates, observed-versus-estimated comparison, hypothetical scenario planning, seven-day district weather, dated official market references, explicit profit/loss estimates, private farm planning and Bangla/English agricultural assistance. Field validation remains planned. The live system panel above reports current availability.' },
  { id: 'stack', title: 'Technology and API', body: 'React and TypeScript on Vercel; FastAPI on Render; PostgreSQL on Neon; scikit-learn, ChromaDB and a Groq-hosted language model. Public REST paths include /api/models/status and /api/weather/forecast; private tools enforce session and role checks.' },
  { id: 'data-flow', title: 'Data flow', body: 'Crop, district and season select the relevant historical and model records. Each output is labeled by method. For profit, the user supplies the selling quote and costs; private plans are stored under the signed-in account.' },
  { id: 'performance', title: 'Performance and scalability', body: 'Seasonal estimates are prepared ahead of requests. Weather results are cached and use an independent 7Timer backup providing temperature, humidity, wind bands and precipitation outlook where available. Cold starts and provider limits can affect response times. Production load testing is not claimed.' },
  { id: 'metrics', title: 'Metrics', body: 'The live system view reads current public model catalog and forecast availability. Farmer usage and private records are not disclosed. Product impact remains to be measured.' },
  { id: 'changelog', title: 'Changelog', body: 'The current release aligns Dashboard and Yield Insights, distinguishes observations from estimates, clarifies scenario assumptions, shows explicit profit or loss and dated market references, and keeps district weather available through a labeled fallback.' },
];
export const diagramDefaults: Record<string, string[]> = {
  architecture: ['React / Vercel', 'FastAPI / Render', 'Forecast, RAG and advisory', 'Neon / model catalog'],
  'data-flow': ['Crop, district and season', 'Validate and match', 'Estimate and explain', 'Compare or save a plan'],
};
export const defaultContent = (current: Section[]): Content => ({
  sections: [...pitch.slice(0, 4), ...current.filter(s => s.id === 'walkthrough'), ...pitch.slice(4),
    ...current.filter(s => s.id !== 'walkthrough'), ...details], contributors: [],
});
