import { useEffect, useRef, useState } from 'react';
import { Volume2, VolumeX } from 'lucide-react';
import { type Language, useLanguage } from '../../context/LanguageContext';

type Status = 'idle' | 'loading' | 'playing' | 'unsupported' | 'no-voice' | 'audio-error';
type SpeechRun = {
  stop: (status?: Status) => void;
};

// Speech synthesis is shared by the page. Only the current control may stop it.
let activeRun: SpeechRun | undefined;

const VOICE_WAIT_MS = 1800;
const START_WAIT_MS = 6000;
const CHUNK_LIMIT = 180;

function getVoice(voices: SpeechSynthesisVoice[], language: Language, online = false) {
  const locale = (voice: SpeechSynthesisVoice) => voice.lang.replace(/_/g, '-').toLowerCase();
  // The separate online button is the only route to a browser-provided remote voice.
  const choices = voices.filter((voice) =>
    voice.localService === !online && locale(voice).split('-')[0] === language
  );
  const preferred = language === 'bn' ? ['bn-bd', 'bn-in'] : ['en-us', 'en-gb'];
  return (language === 'en' ? choices.find((voice) => voice.default) : undefined)
    ?? preferred.map((tag) => choices.find((voice) => locale(voice) === tag)).find(Boolean)
    ?? choices[0];
}

function splitForSpeech(text: string) {
  const chunks: string[] = [];
  let current = '';
  for (const word of text.trim().split(/\s+/)) {
    if (!word) continue;
    const parts = Array.from(word);
    // Cap long unbroken words as well; slice by code point, not UTF-16 units.
    for (let index = 0; index < parts.length; index += CHUNK_LIMIT) {
      const piece = parts.slice(index, index + CHUNK_LIMIT).join('');
      if (current && current.length + piece.length + 1 > CHUNK_LIMIT) {
        chunks.push(current);
        current = '';
      }
      current = current ? `${current} ${piece}` : piece;
      if (current.length >= CHUNK_LIMIT / 2 && /[।.!?]$/.test(piece)) {
        chunks.push(current);
        current = '';
      }
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

interface AdvisoryListenButtonProps {
  advisoryText: string;
  actionItems?: string[];
  englishAdvice?: readonly string[] | null;
  englishFromRulebook?: boolean;
  compact?: boolean;
}

export function AdvisoryListenButton({
  advisoryText, actionItems, englishAdvice, englishFromRulebook = false, compact = false,
}: AdvisoryListenButtonProps) {
  const { language, t } = useLanguage();
  const [status, setStatus] = useState<Status>('idle');
  const [onlineAvailable, setOnlineAvailable] = useState(false);
  const runRef = useRef<SpeechRun | undefined>(undefined);
  const actions = actionItems?.map((item) => item.trim()).filter(Boolean) ?? [];
  const bangla = [
    advisoryText.trim(),
    ...(actions.length ? ['করণীয় পদক্ষেপসমূহ:', ...actions] : []),
  ];
  // Never fall back to speaking Bangla with an English voice.
  const english = (englishAdvice ?? []).map((item) => item.trim())
    .filter((item) => item && !/[\u0980-\u09ff]/u.test(item));
  const sentences = language === 'bn' ? bangla : english;
  const text = sentences.filter(Boolean).map((sentence) =>
    /[।.!?:]$/.test(sentence) ? sentence : (sentence + (language === 'bn' ? '।' : '.'))
  ).join(' ');

  useEffect(() => {
    // Chromium can load voices asynchronously, even before the first click.
    window.speechSynthesis?.getVoices();
  }, []);
  useEffect(() => {
    setStatus('idle');
    setOnlineAvailable(false);
    return () => runRef.current?.stop();
  }, [text, language]);

  const toggle = (online = false) => {
    if (runRef.current) {
      runRef.current.stop();
      return;
    }
    const synth = window.speechSynthesis;
    if (!synth || typeof window.SpeechSynthesisUtterance !== 'function') {
      setStatus('unsupported');
      return;
    }

    activeRun?.stop();
    const chunks = splitForSpeech(text);
    let timer: ReturnType<typeof setTimeout> | undefined;
    let current: SpeechSynthesisUtterance | undefined;
    let removeVoiceListener: (() => void) | undefined;
    let startedSpeech = false;
    const run: SpeechRun = {
      stop(next = 'idle') {
        if (activeRun !== run) return;
        activeRun = undefined;
        runRef.current = undefined;
        clearTimeout(timer);
        removeVoiceListener?.();
        current = undefined;
        if (startedSpeech) synth.cancel();
        if (!online && (next === 'no-voice' || next === 'audio-error')) {
          setOnlineAvailable(Boolean(getVoice(synth.getVoices(), language, true)));
        }
        setStatus(next);
      },
    };
    runRef.current = run;
    activeRun = run;
    setOnlineAvailable(false);
    setStatus('loading');

    function play(index: number, voice: SpeechSynthesisVoice) {
      if (activeRun !== run) return;
      if (index >= chunks.length) {
        startedSpeech = false;
        run.stop();
        return;
      }
      try {
        const utterance = new window.SpeechSynthesisUtterance(chunks[index]);
        current = utterance; // Keep a strong reference until callbacks finish.
        utterance.lang = voice.lang.replace(/_/g, '-');
        utterance.voice = voice;
        utterance.rate = 0.95;
        let reportedStart = false;
        utterance.onstart = () => {
          if (current !== utterance || activeRun !== run) return;
          clearTimeout(timer);
          reportedStart = true;
          // Also recover if a browser starts but never sends an end event.
          timer = setTimeout(() => run.stop('audio-error'), 45_000);
          setStatus('playing');
        };
        utterance.onend = () => {
          if (current !== utterance || activeRun !== run) return;
          clearTimeout(timer);
          if (reportedStart) play(index + 1, voice);
          else run.stop('audio-error');
        };
        utterance.onerror = (event) => {
          if (current !== utterance || activeRun !== run) return;
          run.stop(event.error === 'voice-unavailable' || event.error === 'language-unavailable'
            ? 'no-voice'
            : 'audio-error');
        };
        timer = setTimeout(() => run.stop('audio-error'), START_WAIT_MS);
        startedSpeech = true;
        if (synth.paused) synth.resume();
        synth.speak(utterance);
      } catch {
        run.stop('audio-error');
      }
    }

    function tryVoice() {
      if (activeRun !== run) return false;
      const voice = getVoice(synth.getVoices(), language, online);
      if (!voice) return false;
      clearTimeout(timer);
      removeVoiceListener?.();
      removeVoiceListener = undefined;
      play(0, voice);
      return true;
    }

    if (tryVoice()) return;
    const onVoicesChanged = () => { tryVoice(); };
    synth.addEventListener('voiceschanged', onVoicesChanged);
    removeVoiceListener = () => synth.removeEventListener('voiceschanged', onVoicesChanged);
    timer = setTimeout(() => {
      if (!tryVoice()) run.stop('no-voice');
    }, VOICE_WAIT_MS);
  };

  const active = status === 'loading' || status === 'playing';
  const label = active ? t('থামান', 'Stop') : t('শুনুন', 'Listen');
  const feedback = status === 'loading'
    ? t('অডিও চালু হচ্ছে…', 'Starting audio…')
    : status === 'unsupported'
      ? t('এই ব্রাউজারে লেখা শুনতে পারবেন না। নিচে পরামর্শটি পড়ুন।', 'This browser cannot read the advice aloud. You can still read it on this page.')
      : status === 'no-voice'
        ? t('এই ডিভাইসে বাংলা ভয়েস পাওয়া যায়নি। বাংলা ভয়েস আছে এমন ডিভাইসে চেষ্টা করুন, অথবা পরামর্শটি পড়ুন।', 'No on-device English voice is available. Try a device with an English voice, or read the advice on this page.')
        : status === 'audio-error'
          ? t('অডিও চালু করা যায়নি। আবার শুনুন চাপুন, অথবা পরামর্শটি পড়ুন।', 'Audio could not play. Tap Listen to retry, or read the advice on this page.')
          : '';

  if (!text) {
    return language === 'en' && bangla.some(Boolean) ? (
      <p className="text-[11px] text-slate-700">
        English audio is not available for this advice. Switch to বাংলা to listen in Bengali.
      </p>
    ) : null;
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={() => toggle()}
        aria-label={label}
        title={active ? label : t('বাংলায় শুনুন', 'Listen in English')}
        className={`inline-flex items-center gap-1.5 border font-semibold transition ${
          compact ? 'rounded-full px-3 py-1 text-[11px]' : 'rounded-xl p-2 text-xs'
        } ${
          active ? 'bg-rose-50 border-rose-300 text-rose-700' : 'bg-white hover:bg-emerald-50 border-emerald-300 text-emerald-800'
        }`}
      >
        {active ? <VolumeX className="size-4" aria-hidden="true" /> : <Volume2 className="size-4" aria-hidden="true" />}
        <span>{label}</span>
      </button>
      <span className="text-[11px] text-slate-700" role="status">{feedback}</span>
      {language === 'en' && englishFromRulebook && (
        <span className="text-[11px] text-slate-700">English audio reads the matched rulebook guidance.</span>
      )}
      {onlineAvailable && !active && (
        <div className="w-full space-y-1 text-[11px] text-slate-700">
          <p>
            {t(
              'অনলাইন ভয়েস বেছে নিলে পরামর্শের লেখা ব্রাউজারের ভয়েস সেবায় পাঠানো হতে পারে।',
              'If you choose the online voice, your browser may send the advisory text to its voice provider.'
            )}
          </p>
          <button
            type="button"
            onClick={() => toggle(true)}
            className="rounded-full border border-emerald-300 bg-white px-3 py-1 font-semibold text-emerald-800 hover:bg-emerald-50"
          >
            {t('ব্রাউজারের অনলাইন বাংলা ভয়েস ব্যবহার করুন', 'Use browser online English voice')}
          </button>
        </div>
      )}
    </div>
  );
}
