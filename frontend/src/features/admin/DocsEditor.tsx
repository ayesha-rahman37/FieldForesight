import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, diagramDefaults, endpoint } from './docsModule';
import type { AdminState, Content, Contributor, Section, Settings } from './docsModule';

const field = 'mt-1 block w-full rounded-lg border border-slate-300 bg-white p-2 text-slate-900';
const button = 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-900 disabled:opacity-50';
const primary = 'rounded-lg bg-emerald-800 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50';
const blank: Contributor = { name: '', role: '', image_url: null, contact_email: null };

function localDate(value: string | null): string {
  if (!value) return '';
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function DocsEditor({ initial }: { initial: Content }) {
  const [state, setState] = useState<AdminState | null>(null);
  const [content, setContent] = useState(initial);
  const [enabled, setEnabled] = useState(true);
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState(false);
  const [dragging, setDragging] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    api.get<AdminState>(endpoint + '/admin').then(({ data }) => {
      if (!active) return;
      setState(data);
      setContent(data.draft ?? data.published ?? initial);
      setEnabled(data.settings.enabled);
      setStart(localDate(data.settings.starts_at));
      setEnd(localDate(data.settings.ends_at));
    }).catch(() => {
      if (active) { setError(true); setMessage('Could not load admin settings. Verify the signed-in role and reload.'); }
    });
    return () => { active = false; };
  }, [initial]);

  async function save(action: 'draft' | 'publish' | 'visibility') {
    if (!state || busy) return;
    setBusy(true);
    setError(false);
    setMessage('');
    try {
      const settings: Settings = action === 'visibility' ? {
        enabled, starts_at: start ? new Date(start).toISOString() : null,
        ends_at: end ? new Date(end).toISOString() : null,
      } : state.settings;
      if (action === 'visibility' && start && end && new Date(start) >= new Date(end)) {
        setError(true); setMessage('The end must be after the start.'); return;
      }
      const result = await api.put<AdminState>(endpoint + '/admin', {
        revision: state.revision, settings, content: action === 'visibility' ? { sections: [], contributors: [] } : content, action,
      });
      setState(result.data);
      setMessage(action === 'draft' ? 'Draft saved. The public page is unchanged.' : action === 'publish' ? 'Content published. Access follows the saved schedule.' : 'Public access settings saved.');
    } catch (cause) {
      const status = (cause as { response?: { status?: number } }).response?.status;
      setError(true);
      setMessage(status === 409 ? 'Another edit was saved. Reload before saving again.' : status === 422 ? 'Check section titles and text, public contact emails and HTTPS image URLs.' : 'The changes could not be saved.');
    } finally { setBusy(false); }
  }

  function modifySection(index: number, next: Partial<Section>) {
    setContent(prev => ({ ...prev, sections: prev.sections.map((s, i) => i === index ? { ...s, ...next } : s) }));
  }
  function move(index: number, offset: number) {
    setContent(prev => {
      const sections = [...prev.sections];
      const to = index + offset;
      if (to < 0 || to >= sections.length) return prev;
      const [section] = sections.splice(index, 1);
      sections.splice(to, 0, section);
      return { ...prev, sections };
    });
  }
  function modifyContributor(index: number, next: Partial<Contributor>) {
    setContent(prev => ({ ...prev, contributors: prev.contributors.map((member, i) => i === index ? { ...member, ...next } : member) }));
  }

  return <main className="mx-auto max-w-5xl space-y-6 px-4 py-8">
    <header><Link className="underline" to="/docs">Open public docs</Link><h1 className="mt-2 text-3xl font-bold">Docs publishing</h1></header>
    {message && <p role={error ? 'alert' : 'status'} className={error ? 'text-red-700' : 'text-emerald-800'}>{message}</p>}
    {!state && !error && <p role="status">Loading publishing controls…</p>}
    {state && <>
      <section className="space-y-3 rounded-xl border bg-white p-5 text-slate-900">
        <h2 className="text-xl font-bold">Public access and scheduling</h2>
        <label className="flex items-center gap-2"><input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} /> Public documentation enabled</label>
        <p className="text-sm text-slate-700">Times use this computer’s time zone ({Intl.DateTimeFormat().resolvedOptions().timeZone}). Leave either date empty for no limit.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>Start (optional)<input className={field} type="datetime-local" value={start} onChange={e => setStart(e.target.value)} /></label>
          <label>End (optional)<input className={field} type="datetime-local" value={end} onChange={e => setEnd(e.target.value)} /></label>
        </div>
        <button type="button" className={primary} disabled={busy} onClick={() => void save('visibility')}>Save public access</button>
      </section>
      <section className="space-y-3 rounded-xl border bg-white p-5 text-slate-900">
        <h2 className="text-xl font-bold">Pitch and technical sections</h2>
        {content.sections.map((section, i) => <details key={section.id} className="rounded-lg border p-3" onDragOver={e => { if (dragging !== null) e.preventDefault(); }} onDrop={e => { e.preventDefault(); if (dragging !== null) move(dragging, i - dragging); setDragging(null); }}>
          <summary className="cursor-pointer font-semibold" draggable onDragStart={e => { setDragging(i); e.dataTransfer.setData('text/plain', section.id); }} onDragEnd={() => setDragging(null)}>{i + 1}. {section.title || section.id}</summary>
          <div className="mt-3 space-y-2">
            <label>Title<input className={field} maxLength={140} value={section.title} onChange={e => modifySection(i, { title: e.target.value })} /></label>
            <label>Content<textarea className={field} rows={5} maxLength={5000} value={section.body} onChange={e => modifySection(i, { body: e.target.value })} /></label>
            {diagramDefaults[section.id] && <fieldset className="rounded border p-3"><legend>Diagram steps</legend>
              {(section.diagram?.length ? section.diagram : diagramDefaults[section.id]).map((label, idx) => <label key={idx}>Step {idx + 1}<input className={field} value={label} maxLength={44} onChange={e => { const diagram = [...(section.diagram?.length ? section.diagram : diagramDefaults[section.id])]; diagram[idx] = e.target.value; modifySection(i, { diagram }); }} /></label>)}
            </fieldset>}
            <div aria-label="Section preview" className="rounded border bg-slate-50 p-3"><p className="font-bold">{section.title}</p><p className="mt-2 whitespace-pre-line">{section.body}</p></div>
            <div className="flex flex-wrap gap-2"><button className={button} type="button" disabled={i === 0} onClick={() => move(i, -1)}>Move up</button><button className={button} type="button" disabled={i === content.sections.length - 1} onClick={() => move(i, 1)}>Move down</button></div>
          </div>
        </details>)}
      </section>
      <section className="space-y-3 rounded-xl border bg-white p-5 text-slate-900">
        <h2 className="text-xl font-bold">Public contributors</h2>
        <p className="text-sm text-slate-700">Only enter contact details and images approved for public sharing. App account details are never imported.</p>
        {content.contributors.map((member, i) => <div key={i} className="grid gap-2 rounded-lg border p-3 sm:grid-cols-2">
          <label>Name<input className={field} maxLength={140} value={member.name} onChange={e => modifyContributor(i, { name: e.target.value })} /></label>
          <label>Role<input className={field} maxLength={140} value={member.role} onChange={e => modifyContributor(i, { role: e.target.value })} /></label>
          <label>Public email<input type="email" className={field} value={member.contact_email ?? ''} onChange={e => modifyContributor(i, { contact_email: e.target.value.trim() || null })} /></label>
          <label>Approved HTTPS image URL<input type="url" className={field} value={member.image_url ?? ''} onChange={e => modifyContributor(i, { image_url: e.target.value.trim() || null })} /></label>
          <button type="button" className={button} onClick={() => setContent(prev => ({ ...prev, contributors: prev.contributors.filter((_, idx) => idx !== i) }))}>Remove contributor</button>
        </div>)}
        <button type="button" className={button} disabled={content.contributors.length >= 16} onClick={() => setContent(prev => ({ ...prev, contributors: [...prev.contributors, { ...blank }] }))}>Add contributor</button>
      </section>
      <div className="sticky bottom-0 flex flex-wrap items-center gap-3 rounded-lg border bg-white p-3 text-slate-900 shadow">
        <button type="button" className={button} disabled={busy} onClick={() => void save('draft')}>Save draft</button>
        <button type="button" className={primary} disabled={busy} onClick={() => void save('publish')}>Publish to public docs</button>
        {message && <span role={error ? 'alert' : 'status'}>{message}</span>}
      </div>
    </>}
  </main>;
}
