import { useEffect, useRef } from "react";
import { audioUrl, useRadio } from "../../state/radio";

type Graph = { context: AudioContext; low: BiquadFilterNode; high: BiquadFilterNode; gain: GainNode; analyser: AnalyserNode };

export function RadioEngine() {
  const audio = useRef<HTMLAudioElement>(null);
  const graph = useRef<Graph | null>(null);
  const track = useRadio(s => s.queue[s.index]?.path);
  const playing = useRadio(s => s.playing);
  const version = useRadio(s => s.startVersion);
  const seekVersion = useRadio(s => s.seekVersion);
  const volume = useRadio(s => s.volume);
  const eq = useRadio(s => s.eq);

  useEffect(() => {
    const a = audio.current;
    if (!a) return;
    if (track && a.dataset.track !== track) {
      a.src = audioUrl(track); a.dataset.track = track;
    } else if (track && a.currentTime > 0 && useRadio.getState().position === 0) {
      a.currentTime = 0;
    }
    if (playing && track) {
      let cancelled = false;
      const start = async () => {
        if (graph.current?.context.state === "suspended") await graph.current.context.resume();
        if (!cancelled) await a.play();
      };
      void start().catch(() => { if (!cancelled) useRadio.setState({ playing: false, error: true }); });
      return () => { cancelled = true; };
    }
    a.pause();
  }, [track, playing, version]);

  useEffect(() => {
    if (audio.current) audio.current.volume = volume;
  }, [volume]);
  useEffect(() => {
    if (audio.current && audio.current.readyState >= 1 && seekVersion) audio.current.currentTime = useRadio.getState().position;
  }, [seekVersion]);
  useEffect(() => {
    const a = audio.current;
    if (!a) return;
    if (!graph.current && (playing || eq.bass || eq.treble)) {
      try {
        const context = new AudioContext(), source = context.createMediaElementSource(a);
        const low = context.createBiquadFilter(), high = context.createBiquadFilter(), gain = context.createGain();
        const analyser = context.createAnalyser();
        analyser.fftSize = 1024;
        analyser.smoothingTimeConstant = 0.2;
        low.type = "lowshelf"; high.type = "highshelf";
        source.connect(low).connect(high).connect(gain).connect(analyser).connect(context.destination);
        graph.current = { context, low, high, gain, analyser };
        void context.resume();
      } catch { useRadio.setState({ error: true }); }
    }
    const g = graph.current;
    if (g) {
      g.low.frequency.value = eq.lowHz; g.high.frequency.value = eq.highHz;
      g.low.gain.value = eq.bass; g.high.gain.value = eq.treble;
      g.gain.gain.value = 10 ** (-Math.max(0, eq.bass, eq.treble) / 20);
    }
  }, [eq, playing]);
  useEffect(() => {
    const analyser = graph.current?.analyser;
    if (!playing || !analyser) return;
    const spectrum = new Uint8Array(analyser.frequencyBinCount);
    const previous = new Uint8Array(analyser.frequencyBinCount);
    let average = 0, lastBeat = -Infinity, lastFrame = 0, frame = 0;
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (now - lastFrame < 25) return;
      lastFrame = now;
      analyser.getByteFrequencyData(spectrum);
      let bass = 0, treble = 0;
      for (let i = 1; i < 100; i++) {
        const onset = Math.max(0, spectrum[i] - previous[i]);
        if (i < 12) bass += onset / 11;
        else treble += onset / 88;
      }
      previous.set(spectrum);
      const flux = bass * 0.65 + treble * 0.35;
      if (flux > Math.max(2.5, average * 1.6) && now - lastBeat > 180) {
        lastBeat = now;
        window.dispatchEvent(new CustomEvent("radio-beat", { detail: bass > treble ? 1 : 0 }));
      }
      average += (flux - average) * 0.12;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, track]);
  useEffect(() => () => { if (graph.current) { void graph.current.context.close(); graph.current = null; } }, []);

  return <audio ref={audio} preload="metadata" hidden
    onLoadedMetadata={e => {
      const state = useRadio.getState();
      if (state.position > 0) e.currentTarget.currentTime = state.position;
      useRadio.setState({ duration: Number.isFinite(e.currentTarget.duration) ? e.currentTarget.duration : 0 });
    }}
    onTimeUpdate={e => useRadio.setState({ position: e.currentTarget.currentTime })}
    onEnded={() => useRadio.getState().ended()}
    onError={() => { if (track) useRadio.setState({ playing: false, error: true }); }} />;
}
