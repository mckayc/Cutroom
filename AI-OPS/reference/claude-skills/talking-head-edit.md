---
name: "talking-head-edit"
description: "Rough-cut McKay's talking-head A-roll (GoTechGeek or McKay C) in DaVinci Resolve: remove false starts, stutters and pauses, with confidence levels per edit type."
---

# Talking-head edit (learned from McKay's own cuts)

Source of truth: McKay re-edited the Upper Carousel video (Dec 2026) himself after rejecting my cut. His timeline "Upper Carousel - What is going on — RapidCut": 16:30 raw → 10:08, 97 clips, all on V1, no reordering, no zoom, no transitions. My cut was 10:33 in 43 clips. We kept 97% of the same source material, so **content selection is not the problem. Tightness and micro-stutters are.**

Second data point (Webcams - What to know, Dec 2026): starting from RapidCut (6:32), my cut was 5:46. He kept every high-confidence cut and every green-marked cut, then fine-tuned it to 5:15. My retake and stutter choices were right. What he changed is listed under "Lessons from the Webcams video" below.

## Keep Resolve time short (McKay's rule)

McKay spends most of the day in Resolve, so I do the prep somewhere else and touch Resolve only briefly at the end.

**Outside Resolve (all the prep):**
- Get the audio straight from the source recordings with ffmpeg on the device shell, into `Delete\_claude\aud\` (`ffmpeg -i Review.mkv -vn -ac 1 -ar 16000 Delete/_claude/aud/rv.wav`). Don't render from Resolve, and don't use Resolve's Transcribe Audio: it ties up Resolve for minutes.
- **Transcribe on his GPU** (RTX 3060, Dec 2026): `AI-OPS\toolkit\gpu\run.bat transcribe.py <file> --out <project>\Delete\_claude\<dir> --prompt "<brand words>"`, launched through Resolve's `run_script_unsafe` (see the local-gpu-tools skill). Use faster-whisper large-v3-turbo: about 30x realtime, with punctuation and word timings in JSON. Use it for the whole file, the chunks, and the stitched-cut check. The old whisper.cpp path below is the fallback when Resolve or the GPU isn't available: his saved model `D:\0ngoing Projects Drive\Current Project Videos\D:\AI\LLMs\whisper\ggml-base.en.bin` (whisper.cpp format). Shared editing resources (toolkit, models, the Video Editing Playbook.md backup) live in `AI-OPS\docs\guides\`; any new editing-related shared folder goes there too, while per-project folders stay in the project folder. **All my working data for a video (audio, transcripts and chunk text, pieces, keep lists, stitched check audio, scripts, notes) goes in `<project>\Delete\_claude\`.** Copy anything I build in my workspace back there, so nothing lives only in the workspace. McKay deletes `Delete\` after he has verified and exported, which cleans it up. `graphics\` and `graphics-src\` stay in the project root, because the Resolve project links to `graphics\`. Reusable rough-cut scripts (chunk, pieces, dedupe, build2) are in `AI-OPS\toolkit\edit-pipeline\transcript\`. At the start, request access to that folder together with the video's project folder. `pip install --break-system-packages pywhispercpp`, then `Model(path_to_bin, n_threads=2)`. Segment t0/t1 are in centiseconds. For word timings use `token_timestamps=True, max_len=1`. New models go in the same `D:\AI\LLMs\whisper` folder.
- Run silencedetect, build the keep-lists, stitch the kept audio with ffmpeg, re-transcribe it and diff. All of this happens on the files, not in Resolve.
- Render graphics, overlays and text (HyperFrames etc.) to files.

**Inside Resolve (short and sweet):**
- One `run_script` call per job: set the frame rate, create the timelines with the standard tracks (V1 "A-Roll", V2 "B-Roll 1", V3 "B-Roll 2", V4 "Text", V5 "Graphics"; A1 "A-Roll", A2 "B-Roll" muted; see `broll-placement`), AppendToTimeline from the finished keep-list, **link each A-roll video item to its audio item** (`timeline.SetClipsLinked([v, a], True)`; AppendToTimeline leaves them unlinked, so his cuts would only hit one of them), mute the banana audio and add the markers. This track standard replaces older names in other skills ("Claude GFX", "Claude GFX 2", "Claude B-Roll").
- Import and place graphics or text that are already rendered.
- A quick read-back (clip count and length versus the plan) and one or two `get_image` checks. No exploration and no transcription.

## How he edits

- He runs **RapidCut** (auto silence removal) and then fixes things by hand. Expect a timeline name ending in "— RapidCut".
- **Every pause goes.** 53 of his 96 cuts remove under 1 second of silence. He leaves about 0.14 s before a word and cuts right at the end of the last word (0 s tail). Total silence left inside clips: 34 s, versus 47 s in mine.
- **Repeated phrase: keep the last, complete take.** If he says a phrase, stops and says it again, he keeps the later one even when the first was nearly fine.
- **Stutters and doubled words come out**, even inside a sentence: "it's still it's still", "other that other", "but I but", "I would meant I would". I left these in. This is the main thing to fix.
- **Redundant restatements and asides come out**: "this just further solidifies", "this isn't any different from before and", "throughout the rest of the year" (after he had already said "the holiday season").
- **Start the video on the first clean sentence**, even if it isn't the first sentence he recorded. The title card covers the opening.
- **No punch-in zooms, no reordering, no jump-cut softening.** Hard cuts on V1 only. Don't add zooms unless he asks.
- He leaves cuts mid-thought if the next clip carries the sentence. He doesn't need natural-sounding breaths between clips.
- **"Banana, banana, banana" is a b-roll placeholder.** It means "insert video here". Never cut it. Keep the whole banana section (from the first "banana" to the next real sentence) at full length, even if RapidCut removed it as quiet. Disable its audio clip (`SetClipEnabled(False)` on the A1 item) so it is muted but visible, and add a blue duration marker over it named "Insert video".
- **Mark, don't cut, anything I'm unsure of.** Use timeline markers: yellow for low-confidence suggestions (left in, note says what and why), blue for banana b-roll spots, and green at medium-confidence cuts I made so he can listen to them. He steps through them with the Index panel's marker list.

## Lessons from the karaoke and SEHMUA videos (Dec 2026)

- **Cut hands-on unboxing and setup clips exactly like the A-roll: speech only.** Don't keep quiet "demo" stretches because something is happening on screen. He said my first SEHMUA unboxing cut "left too much space with no speech". He covers visuals with b-roll himself.
- **Banana can also mean "insert this other clip here".** On SEHMUA he recorded Review.mkv and Unbox.mkv, said "banana" in the review, and wanted the edited unboxing to replace the banana on a single timeline. When a project has more than one recording, ask how they fit together before building. Mark the join with a cyan "Unboxing starts" marker.
- **Don't keep silent gaps for footage.** On BOTSLAB he cut both gaps I left after "Here's some footage..." (7.6 s and 11.9 s). He lays footage over his speech on V2-V4, so cut the silence like any other pause. Only a spoken "banana" marks a placeholder.
- **A silent product-showcase intro** (camera close-ups before he speaks) gets cut, with a green marker saying it's easy to re-add.
- **Per-chunk Whisper hides stutters inside a chunk** ("just press it, just press it", "And with these... and with the solar panel", "This is, this is"). After stitching the cut, transcribe the whole joined file. For any doubled phrase it shows, split that spot at its micro-silences (-40 dB, 0.1 s) and transcribe each piece separately to find exact cut points.
- **Device voice prompts:** cut greeting and boilerplate prompts ("Thank you for using BOTSLAB, please follow the app instructions", "...commissioned successfully") and all repeats. Keep short progress prompts that show setup working ("Wi-Fi information received", "Wi-Fi connected", "device online"), once each.

## Lessons from the BOTSLAB video (Dec 2026)

My cut 7:32, his 6:53. He kept every green cut and every retake choice, and added nothing back. What he removed on top:
- **Leftover pauses inside my clips (most of the 39 s).** He trimmed 0.25-0.9 s of silence or breath at clip heads and mid-sentence in 20+ places. My chunks are split at -38 dB/0.5 s, so shorter pauses and breaths stay inside them. After building the keep-list, scan every kept piece with silencedetect at -40 dB, d=0.25, and cut any internal or leading pause of 0.3 s or more down to about 0.1 s (split the piece). Breaths count as pauses.
- **Stutters I still missed** (per-chunk Whisper merged them): "just kind of just turn it on" and "secure storage, where you have secure storage" (he kept only one "where you have"). Stitch-and-retranscribe catches some; also scan the whole-file `-ml 1` transcript for repeated short phrases ("just kind of just", "where you have... where you have") inside kept pieces.
- **Yellow markers:** he cut 2 of 3 (the garbled device prompt and "It's already done"), and kept the app-walkthrough fragments but cut one of them ("I don't have a battery"). Short unclear asides in setup sections can be cut as medium confidence, with a green marker.
- **Overlap at joins:** where my piece ended with words that the next piece repeats ("so you can put two and a half" / "so you can put two and a half inch hard drive"), he trimmed the doubled words. After stitching, check every join for a repeated word or two.
- **Never overwrite a timeline.** Rename the earlier Claude cut to "(old)" and build the new one under the original name.
- **Interruptions:** cut off-topic conversations (his wife asking about casting, a phone ring, a dog) and note them on a green marker.
- **Mixed frame rates:** for a 29.97 clip on a 30 fps timeline, source frame = seconds x 29.97. When rebuilding audio from clips, apply `atempo=30/29.97`.

## Lessons from the Bolt Action Pen video (Dec 2026)

- He kept every content decision (retakes, stutters, banana insert, cut intro). Everything he removed (4.4 s) was **non-speech pieces my cut left in**: a sigh (1.8 s), a blank half-second, two pen clicks (0.6 and 0.8 s), and a breath before a sentence after the banana insert (0.5 s).
- **Drop every piece whose transcript is only a bracketed, parenthesised or asterisked tag** ([BLANK_AUDIO], (sighs), (clicking), [XBOX SOUND], *laughs*), **whatever its length**. The dedupe step's noise rule only catches short ones. Re-check the head and tail of each kept range for these before building.
- Product sounds he talks about (a beep, a ringer demo) are the exception: keep them when the speech points at them ("just how satisfying is that" was speech; the click after it was cut).

## Lessons from the Christmas light ornament videos (Dec 2026)

- **Repeated lead-in at the banana join:** when the Review says "Let me show you how this arrives" and the Unbox opens with "This is how it arrives", he cuts the Unbox repeat. At every join, compare the last Review sentence with the first Unbox sentence and drop the second if it says the same thing.
- **Self-corrections:** "It feels like porcelain or ceramic" was cut because he later says "I thought it was ceramic, but it's clearly plastic." If a later line corrects an earlier claim, cut the earlier one (medium confidence; mark it green).
- **Word-level tail trims need padding:** twice he added back about 0.25 s after a sentence I trimmed at the word end ("make this video", "how it works"). End word-level trims at least 0.25 s after the last word's end time, and never on a Whisper-flagged "Thanks"/"Bye" that may be the tail of the last word.
- **Head trims after returning from the banana:** he trimmed about 0.5 s of breath before the first Review sentence after the Unbox insert, the same as on the pen video. Start that clip about 0.1 s before the first word.
- **Multi-video folders:** a main folder can hold a combined video while each subfolder is its own video. Make one Resolve project per video. Put each subfolder's Pixel B-Roll and Unbox into the combined project's B-Roll bin (a subfolder per product). A combined Review's banana with no matching Unbox is a b-roll spot: keep it muted at full length with a blue marker. Resolve projects can be switched with `pm.SaveProject(); pm.LoadProject(name)`, so he doesn't need to switch them.

## Lessons from the Webcams video

- **My mid-clip trims clipped words.** Where I trimmed a clip's tail before a retake, he added 7-9 frames (0.25-0.3 s). Where I trimmed a head, he moved it 3-4 frames later. When cutting inside a RapidCut clip, end about 0.25 s after the last word's onset-based end, and start about 0.1 s before the word. DTW word onsets run early.
- **Trim hesitations at clip heads.** RapidCut leaves short dead air and false breaths at the start of some clips (0.4-3.3 s). He trimmed these. Check each clip's lead-in with silencedetect (-40 dB, 0.12 s) and trim any leading silence of 0.3 s or more down to about 0.14 s.
- **Yellow markers worked.** Of three, he cut one (the "another thing, another thing" stutter) and kept two (an unclear aside and a repeated "it depends" line). Keep using yellow for asides and restatements.
- **He also cut one redundant clause** ("but it's going to last a lot longer", next to a line saying the same thing). That stays low confidence: flag it, don't cut it.
- **Back-to-back restatements (HiSense, Dec 2026):** he cut "because this is pretty heavy" (right after saying it's heavy) and "This is a good-sized speaker" (right after "it's not a small speaker"). When the very next sentence repeats the one before it, cut the weaker one and put a green marker on it (medium confidence). Asides further apart stay yellow.
- **Banana spots:** he dropped the insert clip (here, the webcam-mic recording) straight onto V1 in place of the muted banana section, and set its length himself (30 s became 13.4 s). The muted placeholder plus a blue marker is what he wants.
- **Test/demo inserts are short (HiSense, Dec 2026).** When I place audio-test files at banana spots myself, he trims them hard: Drum Test 16 s → 5.2 s, the first-mic sample 10 s → 1.4 s, and every pause inside the Mic Test talk (1-3.6 s each, plus the drawn-out "and, and, and" I'd flagged). → A pure sound demo (drums, music, a mic sample) gets about 4-6 s; a short mic sample about 1.5-2 s; his talking inside an insert gets the same pause removal as the A-roll.
- **He edits directly on my "Claude cut" timeline.** That's fine. To compare, read its V1 clips (source in/out per clip) and compare the sets of source frames, not clip by clip, because he splits clips.
- **Transcript traps:** a per-clip Whisper transcript can merge a stutter that a whole-file transcript catches ("another thing, another thing"). Treat a disagreement between the two as a stutter candidate. DTW word times also drift by up to about 0.5 s, so don't decide which words differ from DTW alone. Render the final timeline audio and transcribe it.
- **Media:** Resolve 21 now reads his HEVC MKV recordings directly. Don't remux. Every project is 30 fps: set `timelineFrameRate` to 30 before creating the first timeline.

## Lessons from the Income Report video (McKay C, Dec 2026)

Raw 18:05 → my cut 10:18 → his final 10:00. He called the edit great and changed only 570 frames (19 s) across 77 clips. What he changed:

- **Clip heads still have junk.** On about 18 clips he trimmed 5–25 frames of breath, sigh, tongue click or near-silence before the first word. A -38 dB chunk start is not the word onset. Start each piece about 0.05 s before the first word. Check the first 0.6 s of every piece: if Whisper hears a sigh, breath or blank there, or nothing crosses about -30 dB, trim to the word.
- **Doubles at piece boundaries slipped through twice** ("a lot of people, a lot of people" and "I know there's, I know there's people"). The stitched-cut transcript showed them, but split across two piece labels, so I misread them as one phrase. When reading the stitched transcript, compare the last 3–5 words of each piece with the first 3–5 words of the next piece. Treat any overlap as a doubled phrase.
- **A short fragment at the start of a chunk is a false start.** For example, "What?" followed by about 3 s, then "What is happening is…". Cut from the start of the chunk to the start of the full phrase.
- **Tails cut at Whisper word times clip the last word by 4–7 frames** ("newsletters", "videos", "success"). When an end point comes from a word time rather than a silence, add 0.2 s. Better still, find the silence after the word at -50 dB / 0.04 s and cut there.
- **Yellow markers:** he cut a short restatement ("Amazon is just showing these."). He kept a repeated emphasis line ("you absolutely can make a full-time living") and an off-outline aside. Without being prompted, he also cut a setup clause that the next sentence repeats ("If you're trying to gain the skills to make a great YouTube video, if you're always…"). Flag clauses like that in yellow.
- **Noise-gated audio:** this recording had digital silence (-inf) between phrases, so whole-file Whisper times drifted by up to 20 s. Trust per-chunk and per-clip transcripts for timing, never the whole-file word times.

## Lessons from the nwm ONE headphones video (Dec 2026)

He cut 6 s from my 6:34 Review, 1 s from each insert video, 3.6 s from Mic Test and 10 s from Sound Leak.

- **Trim breaths and silence at piece edges.** Whisper piece boundaries (not my word-level trims) often carry 0.3-0.6 s of breath or dead air at the head or tail. He removed eight of these in the Review and more in the inserts. After building the keep-list, run silencedetect (-40 dB, 0.15 s) on each keep's first and last 0.8 s, and trim leading or trailing silence to about 0.1 s. Keep the 0.25 s tail pad only for mid-sentence word-level trims.
- **Misspoken clause followed by a corrected copy = restart.** "You need to be able to hear your cart, and you need to be able to hear your colleagues": he cut the first clause. When Whisper shows a nonsense word in a clause that is immediately repeated with the same structure, cut the first one (medium confidence, green marker).
- **Isolated device sounds with no speech get cut** (a 1 s connect chime in the Bluetooth clip). Keep a device sound only when he talks about it.
- **Test recordings (mic tests) stay mostly continuous,** but still remove pauses over 1 s (for example while switching on a shaver) and the dead tail.
- **Conversation tests (sound leak with his wife): cut the setup lines** ("Okay, so I'm gonna test") and back-and-forth that doesn't move the test forward ("wait, you can't even hear it next to me? ... go back to your seat"). Keep each volume step and her answers.
- **Separate insert videos:** when he wants them in their own timelines, build one per insert (several numbered clips go together in one timeline). Only the main timeline ends in " - Rendered", because that is the only one he renders. Name the others without the suffix, for example "nwm ONE Unbox" or "nwm ONE Mic Test".
- **Inserting those timelines later at the banana spots:** rename the main timeline to "(old)", rebuild it with the muted banana clips replaced by the insert timeline's V1 clips (flattened, not nested), and shift his V2/A2 b-roll by the length change after each insert. His clips have no transform or volume changes to copy (check with GetProperty first). Add cyan markers at each insert start, and carry over his remaining markers.
- **How he uses b-roll:** V2 video plus A2 audio, matched to what he is saying. He reuses the project's own test recordings as b-roll: Sound Leak footage under "I thought my wife could hear it", unboxing close-ups under the comfort and foam section, and a timelapse under "wearing them all day". Next time, add blue markers that suggest a matching clip for each topic.

## McKay C: titles, thumbnails and description file
For every McKay C video, once the audio has been gone over and the "- Rendered" timeline exists, write `<Video> - Titles, Thumbnails and Description.md` in the project folder. It has 20 titles, 20 thumbnail texts (5 words max) and an SEO-friendly YouTube description: a hook with the main keywords in the first 150 characters, a topics paragraph, a call to comment, chapters starting at 0:00 with each at least 10 s (times from the final timeline: map source times through V1), and 3-5 hashtags. Update the file if his edit changes the timing. See podcast-episode-edit for the full format.

## Lessons from the Yaber L3 projector video (Dec 2026)
My cut was 5:22; his was 5:29. He kept everything else as I cut it. What he changed:
- **I cut real speech because a chunk transcript hid it.** A 14 s chunk came back from Whisper as just "and", so I treated it as quiet handling. It actually held a full sentence ("rather than screwing or unscrewing it... simple things like that make this a more premium projector"), and he restored 9.4 s of it. **Rule:** any chunk longer than about 3 s whose text is 2 words or fewer is suspect. Re-transcribe it on its own (split at -40 dB / 0.1 s micro-silences, `-ml 1`) and check its loudness (`volumedetect`) before dropping it. Never drop a whole chunk on a near-empty transcript alone.
- **He cut a redundant praise line** ("Very impressive how well it is.") right after "It's really, really cool." Flag stacked praise or restatement sentences in yellow, as before; he does tend to cut them.
- **A deliberate listen pause** ("Just have a quick listen" to the fan) stayed, but he shortened it from 2.5 s to about 1.8 s. Keep such pauses at about 1.8 s.
- **He adds his own text overlays** (a "Lights on" Text+ on V3 at the daytime footage). Read V3/V4 for Text items before placing graphics, and keep my cards from overlapping them in time and position.

## Product reviews: YouTube description file (every GoTechGeek product review)
McKay used to paste the whole Amazon listing into YouTube. Instead, once his edit is final (usually when graphics are placed), write `<Product> - YouTube Description.md` in the project folder. Base it on the product `.md`, the outline file and his final timeline. Paste-ready, concise, SEO-friendly. **No prices.** Structure:
1. **Hook paragraph (2-3 sentences):** product name and category keywords in the first 150 characters ("Yaber L3 smart projector review"), what I tested, and who it's for.
2. **No product or Amazon link line.** McKay doesn't want one (Dec 2026). Go straight from the hook to the specs.
3. **KEY SPECS:** 8-10 bullets of real stats (brightness, resolution, battery, size and weight, ports, compatibility). Use listing numbers, corrected where his testing or the footage showed otherwise. Skip listing errors.
4. **QUICK ANSWERS:** 5-8 questions buyers search for ("Can you use it with the lights on?", "Is it 4K?", "Does it have Netflix?"), each answered in one or two sentences, from his own findings where he tested it.
5. **CHAPTERS:** start at 0:00, at least 3 chapters and each at least 10 s, one per topic change, with times read from his final "- Rendered" timeline (map source times through V1).
6. **Disclosure line** if he says the video is sponsored or the product was sent ("This video is sponsored by X." / "X sent me this product to review.").
7. **4-6 hashtags:** brand, model, category.
If his edit changes the timing later, update the chapters.

## Lessons from the Black Friday Experiments video (Dec 2026)

He changed very little: 8 spots made longer, 2 made shorter, net +1.5 s on 13:04.
- **Don't cut short pauses inside a sentence.** Every spot he lengthened was a 0.13-0.57 s gap I had removed between words of the same phrase ("kind of - to get", "I'm rich. - So this is", "Friday they are being shown on the - carousel"). It sounded choppy. Only remove pauses between sentences, or gaps of 0.6 s or more inside one.
- **Cut filler sentence starters** like a trailing "So..." before the next sentence (he removed 0.63 s).
- Retakes, stutters and green-marked cuts: he kept all of them.

## Cut points must come from the audio, not from word timestamps (Dec 2026)

The first cuts of the four comparison videos were built from faster-whisper large-v3-turbo word times. They looked fine as text, but in the dash cam video alone 49 of 108 cut points landed inside words and 45 s of pauses stayed in. McKay saw it straight away. The fix, now in `edit-pipeline/cut/` (`loop.bat` runs it on the GPU):
1. `refine_keep.py`: snap each boundary to the nearest silent frame, within -0.22/+0.08 s for starts and -0.08/+0.22 s for ends. If there is none, use the lowest-energy 10 ms. Split out every pause of 0.30 s or more, and pad by at most 0.10 s before and 0.14 s after the speech, never into other speech. OBS gates silence to -180 dB, so a -45 dB threshold is reliable.
2. Stitch to `cut2.wav`, transcribe it, then run `fix_leaks.py`. It diffs that transcript against the intended text (`cut.json`), removes words that leaked in at joins, and restores words that got dropped. Run it 3 times, re-transcribing between rounds.
3. `fix_doubles.py` for repeats he really said ("I really, I really"), and `cut_ranges.py` for anything left over, given as `cut2` times.
4. Check by rendering the timeline audio (Audio Only preset) and counting pauses of 0.4 s or more. Target: zero.

Never check only the text of the stitched transcript. Also measure cut points against the energy envelope.

## Edit types and my confidence

Focus on the high-confidence ones. Offer the low ones as suggestions or leave them to him.

| Edit type | Confidence | Notes |
|---|---|---|
| Remove dead air before the first line and after the last | High | Easy from silencedetect plus the transcript |
| Remove pauses between sentences (silence ≥ 0.5 s) | High | Match his padding: 0.12-0.15 s head, 0-0.05 s tail. Or let RapidCut do it |
| Remove short pauses and breaths inside a clip (0.3 s or more) | High | He does this everywhere. Scan the kept pieces at -40 dB, d=0.25 |
| Remove whole-sentence false starts (he restarts the sentence from the top) | High | Keep the last complete take |
| Find mic or recording problems (no audio, offline media) | High | Check audio levels before anything else |
| Remove repeated words and short stutters inside a sentence | Medium | Needs word timestamps (`--dtw base.en`, `-ojf`). Cut from the micro-gap before the first copy to the micro-gap before the second. Verify by stitching the audio and re-transcribing |
| Choose between two partial takes of the same sentence | Medium | Default to the later take. Whisper text can hide that the takes differ |
| Cut point accuracy (no clipped or doubled syllables) | Medium | Snap to micro-gaps (-40 dB, 0.12 s), then pad: about 0.25 s tail and 0.1 s head on mid-clip trims. Always re-transcribe the joined audio and diff against the script |
| Trim dead air and hesitations at clip heads that RapidCut left | High | Leading silence of 0.3 s or more: trim to about 0.14 s before the first word |
| Remove redundant restatements and asides | Low | A judgment call about his voice and argument. Flag candidates in a list rather than cutting |
| Decide which sections or points to drop for length | Low | He keeps nearly everything he recorded. Don't drop content unless asked |
| Pacing, emphasis, comic timing, reaction pauses | Low | Leave to him |
| Punch-in zooms, reframing | Low | He didn't use any. Only on request |
| B-roll choice and placement | High | Done by `broll-placement` right after the rough cut (Kelvin, Dec 2026: he changed only timing and one shot) |

## Workflow when he asks me to edit

1. Ask whether he has already run RapidCut. RapidCut writes `<video>_rapidcut.fcpxml` next to the recording, and its diagnostic comment lists every keep segment in source seconds, so it can be parsed directly. If he has, start from those segments and only do the retake, stutter and cut-point fixes. If not, do the silence pass too. RapidCut's gaps are reliably silent, but it can't catch retakes, and it removes quiet banana sections, which must be restored.
2. Extract the audio from the source files with ffmpeg, outside Resolve. Transcribe the whole file and each speech chunk with Whisper (word timestamps), with an initial prompt listing names and jargon from the product details McKay gives (for example "Cleer Bridge, Dolby Audio, IPX5, ENC"). Whole-file transcripts miss speech that has music under it. A transcript of the stitched cut catches doubled phrases that sit across a RapidCut segment boundary ("but you can still hear, but you can still hear", "or my wife or my wife"), so always do step 4.
3. Build the keep-list in source seconds. Keep source order.
4. Check: stitch the kept audio with ffmpeg, re-transcribe it (outside Resolve) and diff it against the chunk transcripts. Look for lost words, doubled words, clipped first syllables, and pauses of 0.5 s or more that are left inside a clip. Fix the keep-list before anything goes into Resolve. If McKay gave product details, flag any spoken spec that doesn't match them as a yellow marker.
5. Build a **new** timeline (never edit his) with AppendToTimeline (video plus audio, `endFrame = sourceStart + length`, at 30 fps), all in one `run_script` call. Name the main timeline **"<Product Name> Review - Rendered"** (for example "SEHMUA Dual-Lens Solar Camera Review - Rendered"), with a plain hyphen, so it's obvious which timeline is the final one. Any other timeline (inserts, tests, unboxing) gets no " - Rendered" suffix. If that name already exists, rename the earlier one with " (old)" first. Non-ASCII characters such as an em dash come out garbled through the scripting bridge. Import the original recording; never remux it.
6. Leave the low-confidence suggestions in and add a yellow marker at each one (`timeline.AddMarker(frame, "Yellow", "Possible cut", "'this just further solidifies' - restates previous line", duration)`). Add blue markers over banana spots and green markers at medium-confidence cuts. Also list them in chat with timecodes.
7. Report the length before and after, the number of cuts, and anything I wasn't sure about.
8. **Titles and thumbnail text:** once the product information and his audio have been reviewed, write `<Product> - Titles and Thumbnails.md` into the project folder. Include about 20 YouTube title ideas and about 20 thumbnail texts (5 words max), built around what he emphasizes on camera (his favorite feature, his real-world tests) plus listing facts. Add a few suggested title + thumbnail pairings, and notes on claims to avoid (no prices, nothing the listing contradicts).
9. **B-roll:** if b-roll is in the folder, run `broll-placement` straight away (hero shot first, cover cuts, A2 muted).
10. **Text and graphics, placed right away** (Dec 2026: "Your a-roll editing is good enough… go ahead and add the graphics after you have created them"). Product information from the `.md` file in the project folder, or ask him for it if there isn't one. Build, render, and place them on V5 "Graphics" (V4 "Text" for Text+), timed to my cut, without waiting for his pass.
   - **Render them myself; never hand him the bat to run.** Write `graphics-src\` (with render-all.bat), then launch it on his PC from `run_script_unsafe`: `subprocess.Popen(['cmd','/c','render-all.bat','--child','light'], cwd=<graphics-src>, stdin=DEVNULL, stdout=<graphics-src>\run-console.txt, creationflags=0x08000000|0x00004000)` (no window, below-normal priority, light mode so Resolve stays smooth). Poll `graphics\` on the device shell, do the description/titles files while it renders, then place every card on V5 and check with get_image.
   - Only report the edit as done once the graphics are on the timeline (HiSense, Dec 2026: "You should have already added the graphics").

**"Edit this video" means do everything I can, in one go:** prep, rough cut, inserts/test files, b-roll, graphics rendered and placed, description and titles files. Don't stop partway to hand him a step or ask him to run something. He does his edit after that, unless he says otherwise.
11. **He does his edit after mine** (unless he specifies otherwise), on that timeline, graphics and b-roll included. When he asks, compare his V1/V2/V5 against mine, list what he changed, and propose skill updates. Export only when he asks.

## Placing graphics on his edit

- Render every graphic to a file first, outside Resolve. Resolve is only for importing and placing finished files.

- Read his V1 clips (start, end, source start, source end) via the API. No XML export is needed.
- Map each graphic from source time to his timeline using the V1 clips. Snap it to the start of the phrase it illustrates.
- Put all graphics on **V5 "Graphics"** (the standard tracks: V1 A-Roll, V2 B-Roll 1, V3 B-Roll 2, V4 Text, V5 Graphics). Overlapping cards go on V6 "Graphics 2". For McKay C videos, use V5 "Graphics" for full-screen graphics, V6 "Head Copy" for the head copy in the corner frame and V7 "Graphics 2" for overlays. **Never lock the graphics tracks**: locked tracks don't ripple with his edits, so the graphics and the corner head copies drift out of sync (Black Friday Experiments, Dec 2026).
- Cards on the same track must not overlap: if one card's end runs past the next card's start, Resolve trims the later card's head. End the earlier card first or put the later one on the next track.
- After he edits a timeline that already has full-screen graphics, rebuild the corner head copies from his current V1 under each full-screen item (delete V6, re-append, same Zoom/Pan/Tilt), then check that each copy's source frame matches V1 at the same time.
- Corner-head copies: for each full-screen interval, append the matching V1 pieces to the "Head Copy" track (video only). Use Zoom 0.2708, Pan 622, Tilt -321 for the McKay C head window (x 1308, y 706, 548×310).
- AppendToTimeline: pass `endFrame = sourceStart + length` (no -1). Subtracting 1 leaves 1-frame gaps between clips. Check V3 for gaps after placing.
- Verify with get_image at several full-screen and overlay times. Remind him to save.

## Exporting the final video (always export the project too)

When he asks me to render or export the video, do both steps, in one or two `run_script` calls:

1. **Render the video.** `SaveProject()` first. Use his preset `LoadRenderPreset("MP4 - Quality")`, then `SetRenderSettings({"SelectAllFrames": True, "TargetDir": <project folder>, "CustomName": <timeline name>})`, `AddRenderJob()`, `StartRendering([job])`. Poll `IsRenderingInProgress()` with short sleeps and check `GetRenderJobStatus` reads Complete. Confirm the file's duration with ffprobe on the device (it should equal the timeline length).
2. **Export the Resolve project** to the same project folder: `pm.SaveProject()`, then `pm.ExportProject("<Project Name>", r"<project folder>\<Project Name>.drp", True)` (True includes stills and LUTs). The project must not need to be closed for this.

If he asks for this on a project that isn't open, `SaveProject()` the current one, `LoadProject()` the right one, do the export, and say which project is open afterwards (or switch back if he is mid-edit on the other one).

Report the video file name, its length and size, and the `.drp` path.