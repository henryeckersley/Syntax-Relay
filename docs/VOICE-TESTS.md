# Relay: real-world voice test

Use a blank scratch editor, never a live shell or graded assignment. Tests are voluntary. Relay does not need your audio files. Use a normal speaking voice, no memorized command language. Try each item once, then repeat only failures. Leave the raw transcript untouched until you have copied it for feedback.

## Five minutes: interface

1. Open Relay. Is the first action obvious? Does it explain the download before asking for consent? Note any unclear label or unexplained pause.
2. Open Settings. Enable the shortcut, then switch to a blank document. Hold Control + Option + Space, speak, release. Does the editor keep focus? Is the listening indicator visible before speaking? Does the indicator disappear after finishing?
3. Try press-to-toggle instead. Press once to start and again to finish. Repeat rapidly; the app should not start a second simultaneous recording.
4. Enable copy after dictation, with awareness this replaces clipboard contents. Dictate the first sample and manually paste it into the scratch document. Repeat with deliberately ambiguous speech; it should require review.
5. Cancel a recording mid-sentence. No code should appear. Disconnect a microphone or deny permission only if convenient; the error should explain the next step.

## Spoken samples

| ID | Say naturally | Expected |
| --- | --- | --- |
| 01 | X equals five. [pause] Print x. | Two statements, not one |
| 02 | Set total to zero. Return. Increase total by one. | Two statements; return is a line break in this context |
| 03 | Def square x. [pause] Return x squared. | Function, indented return |
| 04 | Def find underscore letter, open parenthesis letter close parenthesis. For row in range five. For column in range five. If C I P H E R index row index column equals equals letter. Return row comma column. | Exact nested lookup function below |
| 05 | Message equals quote hello slash n world unquote. | String with newline escape |
| 06 | If score is at least ninety, print quote A unquote. Otherwise print quote B unquote. | If/else |
| 07 | Names equals open bracket quote Ada unquote comma quote Grace unquote close bracket. | List of two strings |
| 08 | For i in range ten. Print i. Dedent. Print quote done unquote. | Two prints at different indentation |
| 09 | X equals one return y equals two. | Two assignments, ambiguity warning |
| 10 | Return row comma. | Incomplete tuple is retained and flagged for review; don't invent a second variable |

```python
def find_letter(letter):
    for row in range(5):
        for column in range(5):
            if CIPHER[row][column] == letter:
                return row, column
```

Sample targets are specifications, not claims that current speech recognition passes. In particular the nested lookup is an outstanding audio-quality gate. Use a pause of roughly one second at natural sentence boundaries. Try the same sample once at conversational speed and once deliberately fast.

## Share a failure

Copy the raw transcript and output exactly, before editing. Do not include passwords, schoolwork under assessment, private code or sensitive speech.

```text
Test ID:
Model (Settings):
What I actually said:
Raw transcript:
Python output:
Time after releasing shortcut (approx seconds):
Did the editor keep focus?
Anything visually confusing or annoying:
```

A missing word in the raw transcript is a recognition failure; an accurate transcript with wrong code is an interpretation failure; a shortcut or focus problem is an interaction failure. Keep those separate. Real-world performance needs diverse speakers and devices; synthetic voice tests are not enough.
