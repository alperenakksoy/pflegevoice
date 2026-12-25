import { useCallback, useEffect, useRef, useState } from "react";

export const MAX_SECONDS = 170; // the server accepts 180
const LEVELS = 48;

interface Session {
  stream: MediaStream;
  context: AudioContext;
  recorder: MediaRecorder;
  chunks: Blob[];
  startedAt: number;
  frame: number;
}

export interface Recording {
  audio: Blob;
  seconds: number;
}

/** Records from the microphone and reports the loudness of the last seconds, 0 to 1. */
export function useRecorder(onFull: () => void) {
  const session = useRef<Session | null>(null);
  const attempt = useRef(0);
  const [levels, setLevels] = useState<number[]>([]);
  const [seconds, setSeconds] = useState(0);
  const full = useRef(onFull);
  useEffect(() => {
    full.current = onFull;
  }, [onFull]);

  const release = useCallback(() => {
    attempt.current += 1; // a start that is still waiting for permission must not go on
    const s = session.current;
    if (!s) return;
    session.current = null;
    cancelAnimationFrame(s.frame);
    for (const track of s.stream.getTracks()) track.stop();
    void s.context.close();
  }, []);

  useEffect(() => release, [release]);

  const start = useCallback(async (): Promise<void> => {
    release();
    const mine = attempt.current;
    // `mediaDevices` is missing altogether when the page is not served over HTTPS.
    if (!("mediaDevices" in navigator)) throw new Error("no microphone");
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, noiseSuppression: true, echoCancellation: false, autoGainControl: true },
    });
    if (mine !== attempt.current) {
      for (const track of stream.getTracks()) track.stop();
      return;
    }
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 1024;
    context.createMediaStreamSource(stream).connect(analyser);
    const recorder = new MediaRecorder(stream, { audioBitsPerSecond: 48_000 });
    const s: Session = { stream, context, recorder, chunks: [], startedAt: performance.now(), frame: 0 };
    recorder.ondataavailable = (event) => s.chunks.push(event.data);
    recorder.start();
    session.current = s;
    setLevels([]);
    setSeconds(0);

    const samples = new Float32Array(analyser.fftSize);
    let lastSample = 0;
    const measure = (now: number) => {
      if (session.current !== s) return;
      s.frame = requestAnimationFrame(measure);
      if (now - lastSample < 70) return;
      lastSample = now;
      analyser.getFloatTimeDomainData(samples);
      const loudness = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
      setLevels((previous) => [...previous, Math.min(1, loudness * 6)].slice(-LEVELS));
      const elapsed = (now - s.startedAt) / 1000;
      setSeconds(elapsed);
      if (elapsed >= MAX_SECONDS) full.current();
    };
    s.frame = requestAnimationFrame(measure);
  }, [release]);

  const stop = useCallback(
    () =>
      new Promise<Recording | null>((resolve) => {
        const s = session.current;
        if (!s) {
          resolve(null);
          return;
        }
        s.recorder.onstop = () => {
          const recording = {
            audio: new Blob(s.chunks, { type: s.recorder.mimeType }),
            seconds: (performance.now() - s.startedAt) / 1000,
          };
          release();
          resolve(recording);
        };
        s.recorder.stop();
      }),
    [release],
  );

  return { start, stop, cancel: release, levels, seconds, bars: LEVELS };
}
