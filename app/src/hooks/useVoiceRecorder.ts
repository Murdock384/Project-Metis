import { useEffect, useRef, useState } from "react";
import {
  AudioModule,
  RecordingPresets,
  setAudioModeAsync,
  useAudioRecorder,
  useAudioRecorderState,
} from "expo-audio";

/** Long enough for any request, and well below the upload limit. */
const MAX_SECONDS = 120;

interface VoiceRecorderOptions {
  onRecorded: (uri: string) => void;
  onError: (message: string) => void;
}

export function useVoiceRecorder({ onRecorded, onError }: VoiceRecorderOptions) {
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const state = useAudioRecorderState(recorder, 250);
  const [isRecording, setIsRecording] = useState(false);
  // Guards against double taps while an async start or stop is running.
  const changing = useRef(false);

  const change = async (action: () => Promise<void>, failure: string | null) => {
    if (changing.current) return;
    changing.current = true;
    try {
      await action();
    } catch {
      setIsRecording(false);
      if (failure) onError(failure);
    } finally {
      changing.current = false;
    }
  };

  const start = () =>
    change(async () => {
      const permission = await AudioModule.requestRecordingPermissionsAsync();
      if (!permission.granted) {
        onError("Allow microphone access in your settings to use voice.");
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setIsRecording(true);
    }, "Couldn't start recording. Check that a microphone is available.");

  const finish = (keep: boolean) =>
    change(async () => {
      await recorder.stop();
      setIsRecording(false);
      if (!keep) return;
      if (recorder.uri) onRecorded(recorder.uri);
      else onError("The recording was lost. Please try again.");
    }, keep ? "Couldn't finish the recording. Please try again." : null);

  const seconds = isRecording ? Math.floor(state.durationMillis / 1000) : 0;

  useEffect(() => {
    if (isRecording && seconds >= MAX_SECONDS) finish(true);
  }, [isRecording, seconds]);

  return {
    isRecording,
    seconds,
    start,
    stop: () => finish(true),
    cancel: () => finish(false),
  };
}
