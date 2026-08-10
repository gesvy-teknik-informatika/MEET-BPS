# *Bahasa Indonesia* &mdash; Indonesian (`id`)

This datasheet is for cv-corpus-26.0-2026-06-12 of the Mozilla Common Voice *Scripted Speech* dataset for Indonesian [Bahasa Indonesia - `id`]. The dataset contains 60804 clips representing 67.38 hours of recorded speech (33.76 hours validated) from 671 speakers, recorded from a text corpus of 25,184 sentences.

## Language

### Accents

| Code | Accent | Clips | Speakers |
|---|---|---|---|
| - |  | 5,565 (9.2%) | 60 (8.9%) |

## Demographic information

The dataset includes the following self-declared age and gender distributions. A coverage summary is shown below each table.

### Gender

Self-declared gender information. The table shows clip and speaker counts with percentages. Speakers who did not declare a gender are listed as Unspecified. A dash (-) indicates zero.

| Code | Gender | Clips | Speakers |
|---|---|---|---|
| male_masculine | Male, masculine | 26,420 (43.5%) | 191 (28.5%) |
| female_feminine | Female, feminine | 15,604 (25.7%) | 51 (7.6%) |
| transgender | Transgender | - | - |
| non-binary | Non-binary | - | - |
| do_not_wish_to_say | Prefer not to say | 10 (0.0%) | 1 (0.1%) |
| - | Unspecified | 18,765 (30.9%) | 466 (69.4%) |

*Gender declared: 42,039 of 60,804 clips (69.1%), 205 of 671 speakers (30.6%)*

### Age

Self-declared age information. The table shows clip and speaker counts with percentages. Speakers who did not declare an age are listed as Unspecified. A dash (-) indicates zero.

| Code | Age | Clips | Speakers |
|---|---|---|---|
| teens | Teens | 12,808 (21.1%) | 39 (5.8%) |
| twenties | Twenties | 25,306 (41.6%) | 159 (23.7%) |
| thirties | Thirties | 6,088 (10.0%) | 48 (7.2%) |
| fourties | Fourties | 1,046 (1.7%) | 20 (3.0%) |
| fifties | Fifties | 234 (0.4%) | 3 (0.4%) |
| sixties | Sixties | - | - |
| seventies | Seventies | - | - |
| eighties | Eighties | - | - |
| nineties | Nineties | - | - |
| - | Unspecified | 15,322 (25.2%) | 446 (66.5%) |

*Age declared: 45,482 of 60,804 clips (74.8%), 225 of 671 speakers (33.5%)*

## Data splits for modelling

**Clip buckets**

| Bucket | Clips |
|---|---|
| Validated | 30,465 (50.1%) |
| Invalidated | 2,808 (4.6%) |
| Other | 27,531 (45.3%) |

**Training splits**

| Split | Clips |
|---|---|
| Train | 4,981 (16.3%) |
| Dev | 3,489 (11.5%) |
| Test | 3,700 (12.1%) |

*Training split coverage: 12,170 of 30,465 validated clips (39.9%)*

The dataset contains 30465 validated, 2808 invalidated, and 27531 unresolved clips. The average clip duration is 3.99 seconds.

## Text corpus

**Validated sentences:** 13,335

| Category | Count |
|---|---|
| Unvalidated sentences | 11,849 |
| Pending sentences | 11,836 |
| Rejected sentences | 13 |
| Reported sentences | 364 |

The corpus contains 25,184 sentences: 13,335 validated and 11,849 unvalidated (11,836 pending review, 13 rejected), with 364 reported for review.

### Sample

There follows a randomly selected sample of five sentences from the corpus.

1. *Dia terpilih menjadi anggota tim.*
2. *Langit berwarna biru.*
3. *tujuan aku ingin mempelajari bahasa mu*
4. *Ketika polisi tiba, para pencuri telah melarikan diri.*
5. *Saya bernyanyi sambil berdiri.*

### Sources

| Source | Sentences |
|---|---|
| covost2-en_id | 6,465 (48.5%) |
| sentence-collector | 6,240 (46.8%) |
| http://tatoeba.org | 273 (2.0%) |
| Other | 357 (2.7%) |

### Fields

#### Clips

Each row of a `tsv` file represents a single audio clip, and contains the following information:

- `client_id` - hashed UUID of a given user
- `path` - relative path of the audio file
- `sentence` - the sentence to be read aloud
- `sentence_id` - unique identifier for the sentence
- `sentence_domain` - domain classification(s) of the sentence
- `up_votes` - number of people who said audio matches the text
- `down_votes` - number of people who said audio does not match text
- `age` - age of the speaker[^1]
- `gender` - gender of the speaker[^1]
- `accents` - accents of the speaker[^1]
- `variant` - variant of the language[^1]
- `locale` - locale code of the language
- `segment` - if sentence belongs to a custom dataset segment, it will be listed here

[^1]: For a full list of age, gender, and accent options, see the [demographics spec](https://github.com/common-voice/common-voice/blob/main/web/src/stores/demographics.ts). These will only be reported if the speaker opted in to provide that information.

#### `validated_sentences.tsv`

The `validated_sentences.tsv` file contains one row per validated sentence in the text corpus:

- `sentence_id` - unique identifier for the sentence
- `sentence` - the sentence text
- `variant` - the variant of the language
- `sentence_domain` - the domain(s) the sentence belongs to
- `source` - the source the sentence was collected from
- `is_used` - whether the sentence is still in circulation for recording
- `clips_count` - number of clips recorded for this sentence

#### `unvalidated_sentences.tsv`

The `unvalidated_sentences.tsv` file contains one row per unvalidated sentence in the text corpus:

- `sentence_id` - unique identifier for the sentence
- `sentence` - the sentence text
- `variant` - the variant of the language
- `sentence_domain` - the domain(s) the sentence belongs to
- `source` - the source the sentence was collected from
- `up_votes` - number of upvotes the sentence received
- `down_votes` - number of downvotes the sentence received
- `status` - current status of the sentence (`pending` or `rejected`)

## Get involved

### Community links

- [Common Voice translators on Pontoon](https://pontoon.mozilla.org/id/common-voice/contributors/)
- [Common Voice Communities](https://github.com/common-voice/common-voice/blob/main/docs/COMMUNITIES.md)

### Discussions

- [Common Voice on Matrix](https://chat.mozilla.org/#/room/#common-voice:mozilla.org)
- [Common Voice on Discourse](https://discourse.mozilla.org/t/about-common-voice-readme-first/17218)
- [Common Voice on Discord](https://discord.gg/9QTj9zwn)
- [Common Voice on Telegram](https://t.me/mozilla_common_voice)

### Contribute

- [Speak](https://commonvoice.mozilla.org/id/speak)
- [Write](https://commonvoice.mozilla.org/id/write)
- [Listen](https://commonvoice.mozilla.org/id/listen)
- [Review](https://commonvoice.mozilla.org/id/review)

## Licence

This dataset is released under the [Creative Commons Zero (CC-0)](https://creativecommons.org/public-domain/cc0/) licence. By downloading this data you agree to not determine the identity of speakers in the dataset.
