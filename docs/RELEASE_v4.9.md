# v4.9: history scripts told as one continuous film (50-60 seconds)

From the review of the July 1788 Red Fort video. The pictures, motion and sound were strong; the script was hard
to follow by ear:

- **Lines that did not follow each other.** "पर उसने दीवान-ए-ख़ास पर अपना नियंत्रण जमा लिया" starts with "but"
  with nothing before it to contrast. A fact fix had removed a detail and left the next line hanging.
- **A source sentence in the middle of the action.** "सदाशिव दिनकर के पत्र से इस घटना का पता चलता है" stopped
  the story. An old rule asked the writer to name the witness in the narration.
- **Out of order.** The Maratha rescue came straight after the chaos, with nothing on what Ghulam Qadir did or how
  it ended.
- **A moral nobody had set up** ("कमज़ोर हुकूमत जब दुश्मन पर भरोसा करती है...") and **an ending that only
  repeated the hook** ("...ठीक उसी जुलाई 1788 के हमले से!"). Both came from rules that asked for a spoken takeaway
  and a loop ending.
- **41 seconds**, too short to tell the whole story.

## What changed (script only; pictures, motion and sound are as before)

- **One continuous story.** The writer is told to write the whole narration as one film narration first, in
  strict time order (setting, who wants what, what goes wrong, the turn, the climax, what it changed), with
  simple joining words, simple everyday Hindi, each person introduced once, and then cut it into scenes.
  Scenes can now be one or two short sentences (6-16 words), so a thought is not chopped in half.
- **Sources stay in the story.** A witness is named inside a story sentence ("... ने लिखा कि ...") or shown on
  an info card and in the description, never as a separate sentence.
- **Real endings.** No spoken moral unless the story builds up to it (the takeaway goes in the description), and
  the last line says what finally happened or what it changed instead of repeating the hook.
- **Flow score.** The critic now scores "flow" out of 10 by reading the script aloud. Under 7 costs one rewrite,
  with the broken lines named and rewritten.
- **Rule checks.** A separate source sentence, a first line starting with "but", and an ending that only repeats
  the hook are caught without any AI call.
- **Read-aloud pass.** After the fact check, one last pass fixes joining words, unclear "he/she" and hard words.
  It keeps every line, its picture, every name, date and number; if it adds a number, drops a line or makes the
  script much longer, the original is kept. Switch it off with `smooth = false` under `[script]`.
- **Length 50-60 seconds** with 12 scenes. The new `[script]` settings are added to your `config.toml`
  automatically when the studio starts and override the older `[quality]` length (36 s) and `[images]` scene count:

```toml
[script]
target_seconds = 55
min_seconds = 45
max_seconds = 62
scenes = 12
smooth = true
```

12 pictures cost about 2,500 of the 10,000 free Cloudflare credits a day. Practice mode keeps its short
built-in script.

## The same story in the new style (an example of the style only)

Real videos take their facts from the research and the fact check; this only shows how it should sound.

1. जुलाई 1788, दिल्ली। लाल किले के दरवाज़े एक बागी के लिए खुल गए।
2. वह बागी था गुलाम क़ादिर, एक रोहिल्ला सरदार।
3. बचपन में वह इसी किले में बंधक बनकर रहा था।
4. अब वह बदला और ख़ज़ाना, दोनों लेने लौटा था।
5. बूढ़े बादशाह शाह आलम के पहरेदार बिना लड़े पीछे हट गए।
6. फिर गुलाम क़ादिर ने शाह आलम को गद्दी से उतार दिया।
7. ख़ज़ाने की तलाश में पूरा महल उलट-पलट कर दिया गया।
8. ख़ज़ाना नहीं मिला, तो उसने बूढ़े बादशाह की आँखें छीन लीं।
9. यह ख़बर मराठा सरदार महादजी शिंदे तक पहुँची।
10. अक्टूबर में मराठा सेना दिल्ली पहुँची, और गुलाम क़ादिर भाग निकला।
11. शाह आलम फिर गद्दी पर बैठे, लेकिन अब वे मराठों के सहारे राज करते थे।
12. जिस किले से कभी पूरा हिंदुस्तान चलता था, उसका बादशाह अब सिर्फ़ नाम का बादशाह रह गया।
