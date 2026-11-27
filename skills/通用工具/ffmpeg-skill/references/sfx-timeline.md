# Checked sound-effects timeline

Local producer version `1.0.0` identifies this implementation and appears as `producer_version` in its receipt. Interface version `sfx-timeline/v1` identifies the manifest and receipt contract independently of the main FFmpeg skill package version.

`scripts/_sfx_timeline.py` renders only new effects as a float WAV. The producer returns JSON on stdout and an error JSON on stderr with a nonzero exit. This is a direct CLI interface, not yet registered in the skill contract, MCP, render projects, or shared flags.

```json
{
  "interface_version": "sfx-timeline/v1",
  "final_video": "picture-with-original-sound.mp4",
  "sample_rate": 48000,
  "channels": 1,
  "tail_policy": "truncate",
  "allow_overlap": true,
  "events": [
    {
      "id": "door-01",
      "source": "door.wav",
      "at": 0.25,
      "source_start": 0.1,
      "source_duration": 0.5,
      "gain_db": -4,
      "existing_audio_check": {"status": "absent", "evidence": "checked node 01 against current source"}
    }
  ]
}
```

Paths are relative to the manifest or absolute. Events require unique IDs and nonempty evidence of the check for existing sound. `present` records and skips a node, `absent` renders it; unresolved checks must be resolved upstream. The producer freezes the manifest, final-video and active-source SHA-256 values before media operations, records them in its output, and refuses to export if any changes before output. It preserves each check, source trim, sample offset and actual rendered sample length. Source paths refer to actual audio files. An entirely silent selected interval, missing source, malformed number, invalid trim or clipped SFX sum is an error. `at` is seconds on the final picture clock. Source trims are seconds on the decoded, resampled source; times are rounded to the nearest sample with ties up. Overlaps are mixed without normalizing when explicitly allowed. Mono and stereo are supported.

The final picture must already be settled and have a measurable video stream duration; the producer probes it and derives the final duration automatically. For the novel-video controller, finish the edit and use `fixed-two-line-subtitles` to create the SRT and ASS, burn the ASS into the locked picture, and inspect the subtitles before mixing effects. Use that subtitled video with its original sound as `final_video`. The mixed MP4 is the final delivered MP4, with no later subtitle render. If `duration` is supplied as an additional guard, it must equal the video duration after sample rounding. `error` refuses a tail overrun; `truncate` explicitly cuts it at the final picture end and reports the cut. For a longer tail, first actually extend and verify the final picture, then pass its new path. A tail policy never extends a video. Inputs and existing outputs are never overwritten. Peak is a sample peak for the effects sum, not a true-peak or listening assessment.

```powershell
python scripts/_sfx_timeline.py timeline.json -o sfx.wav --ffmpeg path/to/ffmpeg.exe --ffprobe path/to/ffprobe.exe
python scripts/audio.py picture-with-original-sound.mp4 --effects sfx.wav --effects-volume 0 --on-silent fail -o final.mp4 --json
```

Use the same final picture whose duration the manifest names, and ensure it contains its original audio. Do not pass `--replace`, `--music`, voice processing, main gain or whole-mix fades. `--effects-volume 0` is essential: the event gains are already applied and audio.py otherwise defaults to -14 dB. The mixed MP4 is a new file. Check its actual duration and picture/audio streams, and measure its final combined sample/true peak separately: the SFX-only peak cannot guarantee the sum with the original stays below clipping. A numeric check does not replace listening for sync, dialogue clarity, selection and duplication. Check the original sound at each node before filling the evidence; this code cannot determine whether the evidence is true.

The full `audio.py --json` report records the resolved input and main-audio sources, actual stream and filter chains under `audio`. For a real `--effects` run it also records before/after SHA-256 values for both sources and the executing audio script; dry runs and runs without effects leave those hashes null. For a new video output it records the successful subtitle-preserving or fallback command as `audio.executed_argv`; compare it to `commands` before relying on it, and treat a missing value or mismatch as unverified. Overwriting an existing output uses a staged path, so `executed_argv` is null. Matching these values supports source continuity, not a listening assessment.

For the novel-video controller, retain the SRT and ASS with the mixed MP4; the MP4 must be the exact file recorded as the SFX mix. Inspect speech timing and the actual final picture and sound. `fixed-two-line-subtitles` does not require a Jianying project. Subtitles and perceptual acceptance are not verified by this producer.
