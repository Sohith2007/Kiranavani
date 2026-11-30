import {useEffect, useRef, useState} from 'react';
export function useVoice({onAudio, onError}) {
  const [recording, setRecording] = useState(false);
  const [starting, setStarting] = useState(false);
  const recorder = useRef(null), stream = useRef(null), timer = useRef(null), mounted = useRef(true);
  const release = () => {clearTimeout(timer.current); stream.current?.getTracks().forEach(t => t.stop()); stream.current = null;};
  useEffect(() => () => {mounted.current = false; if (recorder.current) recorder.current.onstop = null; release();}, []);
  async function start() {
    if (recording || starting) return;
    setStarting(true);
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) throw new Error('Microphone recording requires HTTPS or localhost and a supported browser. You can use Wispr Flow in the command box.');
      const media = await navigator.mediaDevices.getUserMedia({audio:true});
      if (!mounted.current) {media.getTracks().forEach(t => t.stop()); return;}
      stream.current = media;
      const mimeType = ['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus'].find(t => MediaRecorder.isTypeSupported(t));
      const rec = new MediaRecorder(media, mimeType ? {mimeType} : undefined);
      recorder.current = rec;
      const chunks = [];
      rec.ondataavailable = e => {if(e.data.size) chunks.push(e.data);};
      rec.onerror = () => {release(); setRecording(false); onError(new Error('Recording failed. Please try again.'));};
      rec.onstop = () => {
        release(); setRecording(false);
        if(mounted.current && chunks.length) {
          const type = rec.mimeType || chunks[0].type;
          onAudio(new Blob(chunks, {type}), type.includes('mp4') ? 'turn.mp4' : type.includes('ogg') ? 'turn.ogg' : 'turn.webm');
        }
      };
      rec.start(); setRecording(true);
      timer.current = setTimeout(() => {if(rec.state === 'recording') rec.stop();}, 60000);
    } catch(error) {release(); onError(error);} finally {if(mounted.current) setStarting(false);}
  }
  function stop() {if(recorder.current?.state === 'recording') recorder.current.stop();}
  return {recording, starting, start, stop};
}
