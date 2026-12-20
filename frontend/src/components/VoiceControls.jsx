import React, { useEffect, useRef, useState } from 'react';
import {
  Mic,
  MicOff,
  Play,
  Pause,
  Square,
  RotateCcw,
  Volume2,
  AlertCircle,
  Loader2,
} from 'lucide-react';

const LANG_OPTIONS = [
  { code: 'en-US', label: 'English (US)' },
  { code: 'ta-IN', label: 'தமிழ் (Tamil)' },
  { code: 'hi-IN', label: 'हिन्दी (Hindi)' },
];

export function VoiceInputButton({ language = 'en-US', onLanguageChange, onTranscript, disabled = false }) {
  const [listening, setListening] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const recognitionRef = useRef(null);

  const SpeechRecognition =
    typeof window !== 'undefined'
      ? window.SpeechRecognition || window.webkitSpeechRecognition
      : null;

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore
      }
    };
  }, []);

  const toggleListening = () => {
    if (!SpeechRecognition) {
      setStatusMsg('Speech recognition is not supported in this browser. Please type your question.');
      return;
    }
    if (listening) {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore
      }
      setListening(false);
      setStatusMsg('');
      return;
    }

    try {
      const rec = new SpeechRecognition();
      rec.lang = language;
      rec.continuous = false;
      rec.interimResults = true;
      rec.maxAlternatives = 1;

      rec.onstart = () => {
        setListening(true);
        setStatusMsg(`Listening (${language})...`);
      };
      rec.onresult = (event) => {
        let transcript = '';
        for (let i = 0; i < event.results.length; i += 1) {
          transcript += event.results[i][0].transcript;
        }
        onTranscript(transcript);
      };
      rec.onerror = (event) => {
        setListening(false);
        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          setStatusMsg('Microphone permission denied. Please allow mic access or type your question.');
        } else if (event.error === 'no-speech') {
          setStatusMsg('No speech detected. Try again or type your question.');
        } else if (event.error === 'language-not-supported') {
          setStatusMsg(`Language ${language} is not supported by this browser's speech recognizer.`);
        } else {
          setStatusMsg(`Voice input unavailable (${event.error}). Falling back to text.`);
        }
      };
      rec.onend = () => {
        setListening(false);
      };

      recognitionRef.current = rec;
      rec.start();
    } catch (err) {
      setListening(false);
      setStatusMsg(`Could not start microphone: ${err.message}`);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <select
        value={language}
        onChange={(e) => onLanguageChange(e.target.value)}
        className="bg-obsidian-950 border border-slate-700 rounded-lg px-2 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-sky-500"
        title="Voice input & output language"
      >
        {LANG_OPTIONS.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </select>

      <button
        type="button"
        disabled={disabled}
        onClick={toggleListening}
        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition ${
          listening
            ? 'bg-rose-500/20 border-rose-500/50 text-rose-200 animate-pulse'
            : 'bg-obsidian-950 border-slate-700 text-slate-300 hover:border-sky-500/50 hover:text-sky-200'
        } disabled:opacity-40`}
        title="Voice input (editable transcript)"
      >
        {listening ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
        {listening ? 'Listening...' : 'Voice'}
      </button>

      {statusMsg && (
        <span className="inline-flex items-center gap-1 text-[11px] text-amber-300">
          {listening ? (
            <Loader2 className="w-3 h-3 animate-spin" />
          ) : (
            <AlertCircle className="w-3 h-3 shrink-0" />
          )}
          {statusMsg}
        </span>
      )}
    </div>
  );
}

export function SpeechPlaybackBar({ text, language = 'en-US' }) {
  const [voices, setVoices] = useState([]);
  const [selectedVoiceURI, setSelectedVoiceURI] = useState('');
  const [rate, setRate] = useState(1.0);
  const [speakingState, setSpeakingState] = useState('idle'); // idle | speaking | paused
  const [warning, setWarning] = useState('');

  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window;

  useEffect(() => {
    if (!supported) return;
    const loadVoices = () => {
      const list = window.speechSynthesis.getVoices() || [];
      setVoices(list);
      const langPrefix = language.split('-')[0].toLowerCase();
      const match =
        list.find((v) => v.lang.toLowerCase() === language.toLowerCase()) ||
        list.find((v) => v.lang.toLowerCase().startsWith(langPrefix));
      if (match) {
        setSelectedVoiceURI(match.voiceURI);
        setWarning('');
      } else if (list.length > 0) {
        setSelectedVoiceURI(list[0].voiceURI);
        if (langPrefix !== 'en') {
          setWarning(`No ${language} TTS voice installed in this browser; using default voice.`);
        } else {
          setWarning('');
        }
      }
    };
    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;
    return () => {
      window.speechSynthesis.cancel();
    };
  }, [supported, language]);

  const speak = () => {
    if (!supported) {
      setWarning('Text-to-speech is not supported in this browser.');
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = language;
    utter.rate = rate;
    const chosen = voices.find((v) => v.voiceURI === selectedVoiceURI);
    if (chosen) utter.voice = chosen;
    utter.onstart = () => setSpeakingState('speaking');
    utter.onend = () => setSpeakingState('idle');
    utter.onerror = () => {
      setSpeakingState('idle');
      setWarning('Speech playback failed or voice unavailable.');
    };
    window.speechSynthesis.speak(utter);
  };

  const pause = () => {
    if (supported && window.speechSynthesis.speaking) {
      window.speechSynthesis.pause();
      setSpeakingState('paused');
    }
  };

  const resume = () => {
    if (supported && window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
      setSpeakingState('speaking');
    }
  };

  const stop = () => {
    if (supported) {
      window.speechSynthesis.cancel();
      setSpeakingState('idle');
    }
  };

  if (!supported) {
    return (
      <div className="text-[11px] text-amber-300 mt-2">
        Browser text-to-speech unavailable. Please read the response text above.
      </div>
    );
  }

  return (
    <div className="mt-3 pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center gap-2 text-xs">
      <span className="inline-flex items-center gap-1 text-slate-400 mr-1">
        <Volume2 className="w-3.5 h-3.5" />
        {speakingState === 'speaking' ? 'Speaking' : speakingState === 'paused' ? 'Paused' : 'Read aloud'}:
      </span>

      {speakingState === 'idle' && (
        <button
          onClick={speak}
          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-700 bg-obsidian-950 text-slate-200 hover:border-sky-500/50"
        >
          <Play className="w-3 h-3" /> Play
        </button>
      )}
      {speakingState === 'speaking' && (
        <button
          onClick={pause}
          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-amber-500/40 bg-amber-500/10 text-amber-200"
        >
          <Pause className="w-3 h-3" /> Pause
        </button>
      )}
      {speakingState === 'paused' && (
        <button
          onClick={resume}
          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
        >
          <Play className="w-3 h-3" /> Resume
        </button>
      )}
      {speakingState !== 'idle' && (
        <>
          <button
            onClick={stop}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-rose-500/40 bg-rose-500/10 text-rose-200"
          >
            <Square className="w-3 h-3" /> Stop
          </button>
          <button
            onClick={speak}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-700 bg-obsidian-950 text-slate-300 hover:text-white"
          >
            <RotateCcw className="w-3 h-3" /> Replay
          </button>
        </>
      )}

      {voices.length > 0 && (
        <select
          value={selectedVoiceURI}
          onChange={(e) => setSelectedVoiceURI(e.target.value)}
          className="bg-obsidian-950 border border-slate-700 rounded px-2 py-1 text-[11px] text-slate-300 max-w-[170px]"
          title="Select TTS voice"
        >
          {voices.slice(0, 25).map((v) => (
            <option key={v.voiceURI} value={v.voiceURI}>
              {v.name} ({v.lang})
            </option>
          ))}
        </select>
      )}

      <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-400">
        Speed
        <input
          type="range"
          min="0.75"
          max="1.5"
          step="0.05"
          value={rate}
          onChange={(e) => setRate(Number(e.target.value))}
          className="w-16 accent-sky-500"
        />
        <span className="font-mono text-slate-300">{rate.toFixed(2)}x</span>
      </label>

      {warning && <span className="text-[11px] text-amber-300 w-full">{warning}</span>}
    </div>
  );
}
