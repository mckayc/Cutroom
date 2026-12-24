# Direct the AI rule destination assignment (2026-12-21 destination-as-mode migration)

Every rule now belongs to exactly one destination. No All scope remains.
Universal rules were copied into each applicable destination and marked copied_from in directions.json.
Product, b-roll, review and banana rules went to GoTechGeek only.
Rules before: 61. Rules after copies: 146.

## cutlist-intent
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove incomplete sentence attempts when the speaker immediately restarts the sentence and delivers a complete version. Preserve any distinct information from the abandoned attempt if it is not repeated in the completed version.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: When multiple attempts at expressing the same thought occur consecutively, keep the most complete and fluent version. Remove earlier attempts only when they genuinely repeat the same information; preserve any distinct information that the earlier attempts contribute.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove accidentally repeated words, especially when the same word is spoken twice consecutively with an unnatural pause, hesitation, or restart between repetitions. Preserve intentional repetition used for emphasis or natural expression.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove duplicated words at sentence boundaries, such as "make, make sense" or "use, use this," when the duplication is an accidental speech repetition.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove repeated phrases when the speaker starts saying something, interrupts themselves, and restarts the same thought. Keep the clearest version while preserving any distinct information that is not repeated.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove unnecessary filler words such as "um," "uh," and similar verbal hesitations when they don't contribute to the natural flow of the sentence. Preserve conversational words that express a genuine reaction, opinion, transition, or qualification.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove stuttering and partial words when the speaker abandons a word and immediately attempts to say it again correctly. Do not remove a word that is part of an intentional sound, demonstration, or expression.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove redundant introductory phrases when the speaker restarts the same sentence, keeping the version that leads into the complete thought. Do not remove introductory wording that provides useful context or distinct information.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: When the speaker repeats a sentence or substantially repeats its meaning immediately afterward, keep the clearest and most complete version. Do not remove a complete sentence simply because the next sentence discusses a related subject or uses similar wording.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove repeated words or phrases caused by the speaker losing their train of thought and trying to resume the sentence. Preserve any distinct information from the earlier attempt that is not included in the resumed sentence.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Preserve intentional repetition used for emphasis, clarification, or natural conversational expression; only remove repetition that appears accidental.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Use the timing and proximity of repeated words and phrases to distinguish accidental stuttering from intentional emphasis or repetition. Also consider the meaning and context, not timing alone.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: When removing a portion of speech, check the words immediately before and after the proposed cut. Retain enough surrounding words to ensure the remaining audio forms a grammatical, understandable, and natural sentence. Never leave broken phrases or missing words that are needed to complete an expression.
- [off] -> GoTechGeek: Repeating of the word banana indicates a placeholder in that location where A-roll should be inserted.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: When a speaker repeats a phrase several times while trying to formulate a thought, retain the clearest, most complete coherent attempt. Do not automatically discard earlier attempts if they contain distinct information that is missing from the final attempt.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove personal qualifiers such as "for me," "personally," and "I think" only when they are accidentally repeated or clearly redundant within the same thought. Preserve them when they express a meaningful personal perspective, opinion, or qualification.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Remove unnecessary repeated conjunctions and transition words, such as "so so," when they are accidental speech repetitions. Preserve transitions that help connect ideas or make the sentence sound natural.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: When consecutive sentences or sentence attempts express the same idea, evaluate them together and combine them into one clean, complete sentence. Remove earlier redundant versions and unnecessary introductory wording, even if those earlier sentences are grammatically correct. Preserve distinct information from the surrounding sentences, and use only the speaker's original words in their original order. Do not rewrite, paraphrase, substitute, or add words.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Do not remove a phrase simply because similar words or sentence structures appear nearby. Only remove it when the speaker is genuinely repeating the same information or restarting the same thought. Preserve separate facts, features, examples, actions, benefits, and explanations, even when they use similar wording.
- [off] -> GoTechGeek: When the speaker lists multiple features, benefits, measurements, examples, or actions, preserve each distinct item. Repeated sentence openings such as "you can," "it has," or "I can" do not make the items redundant. Only remove an item when it is genuinely repeated or clearly abandoned.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Before removing a complete sentence or phrase, determine whether it communicates useful information that is not expressed elsewhere. Do not classify a complete sentence as an abandoned start just because another sentence follows it or discusses a related subject.
- [off] -> GoTechGeek: Never remove a distinct product feature, specification, capability, limitation, or demonstration simply because similar information appears nearby. Preserve specific details even when a later sentence summarizes them more generally.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Preserve natural reactions, opinions, and conversational expressions such as "oh, nice," "I like that," and "unfortunately" when they communicate a genuine reaction, preference, or tone. Do not automatically classify short expressions as filler.
- [off] -> GoTechGeek: Preserve intentional sound effects, playful expressions, and repeated sounds that are part of the content or a product demonstration. Do not classify intentional sounds such as "pew pew" as accidental stuttering.
- [off] -> GoTechGeek, McKay C, TutorialGeek: When the speaker is demonstrating a product, app, feature, or interaction, preserve the spoken instructions, prompts, reactions, and distinct steps that help explain the demonstration. Do not remove them simply because they contain repeated sentence structures.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Only remove speech when there is a clear reason, such as an obvious stutter, abandoned start, redundant attempt, or meaningless filler. If it is unclear whether a phrase is redundant or contains useful information, preserve it and flag it for review rather than deleting it.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Never remove words that complete an expression, name a feature, describe a measurement, or connect related information. For example, do not remove "pressure" from "blood pressure" or "default" from "turned on by default" unless the entire surrounding phrase is being removed.
- [off] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Do not rearrange sentences, phrases, or words. All retained speech must remain in its original chronological order. Editing should only remove unwanted portions of the original recording.
- [on] -> GoTechGeek: When I attempt the same thought several times in a row, keep only the last attempt and cut every earlier one, even if an earlier attempt is a complete sentence. Once I get it right I am done, so the last statement is always the one to keep. Never cut the last attempt in favor of an earlier one.
- [on] -> GoTechGeek, McKay C: The opening hook and the final verdict are the most important parts. Never cut a complete sentence from the first 20 seconds or the closing verdict unless it is a clear retake of the sentence after it.
- [on] -> GoTechGeek: List items and feature names are never redundancy. Never cut a feature mention as a restatement.

## project-plan
- [on] -> GoTechGeek: The review video always starts and finishes the video. All other A-roll goes in the middle, in the banana section, in file name order.

## broll
- [on] -> GoTechGeek: sometimes there may be more than one product. The product folder product information should be the best clue for what the product or products are.
- [on] -> GoTechGeek: take note of the interest level for shots. Showing a product in action will have more interest than simply a closeup of the product.

## graphics-plan
- [on] -> GoTechGeek, McKay C, McKay C - Podcast: Never create numbered lists, numbered slides, or numbered graphic elements, even when the product information or script contains numbered items.
- [on] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Keep graphic text concise and easy to read at a glance.
- [on] -> GoTechGeek, TutorialGeek: Use the same terminology as the product information and the speaker whenever possible.
- [on] -> GoTechGeek: When the product is shown from a steady top-down or overhead view, consider adding callouts identifying visible buttons, ports, controls, components, and other important features.
- [on] -> GoTechGeek: When multiple products are shown together in an overhead or stationary shot, add clear individual product labels to identify each product.
- [on] -> GoTechGeek, TutorialGeek: Do not create callouts for features that cannot be confidently identified from the footage or product information.
- [on] -> GoTechGeek: When the speaker discusses product specifications, consider creating a consolidated specification graphic that includes the important specifications mentioned in the narration.
- [on] -> GoTechGeek: Include additional relevant specifications from Product Info that the speaker does not mention when they provide useful context for evaluating the product.
- [on] -> GoTechGeek: Prioritize specifications that help viewers understand the product's capabilities, performance, compatibility, dimensions, or limitations.
- [on] -> GoTechGeek: When the speaker discusses a product feature without explaining its technical specifications, consider creating a fact card that communicates the relevant product information.
- [on] -> GoTechGeek: Never include a specification or product claim that is not supported by Product Info.
- [on] -> GoTechGeek: In a comparison, if a spec or feature graphic is made for one product, make the matching graphic for every other product with the same rows, so the comparison is fair.

## broll-plan
- [on] -> GoTechGeek: Prioritize b-roll that directly illustrates the exact product, feature, action, or concept being discussed in the corresponding sentence.
- [on] -> GoTechGeek: Prefer close-ups, demonstrations, different camera angles, and visually interesting product footage over repeatedly showing the same general product view.
- [on] -> GoTechGeek: Prioritize footage that shows the product being used whenever the speaker discusses how a feature works.
- [on] -> GoTechGeek: When the speaker discusses a comparison, limitation, or problem, look for footage that visually communicates the comparison, limitation, or problem.
- [on] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Use talking-head footage strategically at important moments, such as introductions, personal opinions, transitions, and conclusions.
- [on] -> GoTechGeek: Do not unnecessarily cover Setup, Test, Mic Test, Demo, or other product demonstration A-roll with b-roll because these recordings are already intended to show the product or demonstrate its features.
- [on] -> GoTechGeek: When selecting b-roll for Review footage, look for corresponding footage from Setup, Test, Mic Test, Demo, and other A-roll recordings whenever it illustrates the narration.
- [on] -> GoTechGeek: Only use phone screen recordings over Review footage when the speaker is discussing or demonstrating something related to the smartphone app.
- [on] -> GoTechGeek: When the speaker is already showing the physical phone in the original A-roll footage, do not add a separate phone screen recording over that footage.
- [on] -> GoTechGeek: Use longer b-roll shots when they contain a meaningful demonstration that benefits from being seen in its entirety.
- [on] -> GoTechGeek, McKay C, McKay C - Podcast, TutorialGeek: Never select b-roll containing visible personal information, including names, addresses, phone numbers, email addresses, account information, or other identifying details.
- [on] -> GoTechGeek: Do not select footage that contradicts what the speaker is saying or misrepresents how the product works.
- [on] -> GoTechGeek: Prioritize using relevant b-roll to cover jump cuts in Review A-roll so edits between separate speaking attempts are not visually distracting.
- [on] -> GoTechGeek: For Setup, Test, Mic Test, Demo, and other demonstration A-roll, only occasionally use b-roll to cover jump cuts when the cut is particularly noticeable or visually distracting.
- [on] -> GoTechGeek: Opening pattern: start with one of the most interesting shots, or b-roll directly related to what I am talking about, for 1 to 2 seconds. Then show my face on the A-roll for 1 to 2 seconds so viewers know I am a real person. Then another great shot, related to what I am talking about or interesting in general, for 2 to 3 seconds. Interesting, face, interesting: set the tone and show it is not simply a voice over video.

