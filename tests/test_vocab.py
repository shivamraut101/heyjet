from heyjet.vocab import apply, learn, learn_from_edit, parse_remember


def test_edit_teaches_the_words_that_changed():
    assert learn_from_edit("I use jet brains every day", "I use JetBrains every day") == [("jet brains", "JetBrains")]


def test_case_only_fix_is_learned():
    assert learn_from_edit("ask pixory about it.", "ask Pixory about it.") == [("pixory", "Pixory")]


def test_punctuation_changes_and_rewrites_are_not_learned():
    assert learn_from_edit("hello there", "Hello there!") == [("hello", "Hello")]  # case counts, "!" doesn't
    assert learn_from_edit("see you at five", "I will be there by 6 pm, see you then") == []  # a rewrite


def test_long_replacements_are_not_learned():
    assert learn_from_edit("we met the client", "we met the people who run the whole account team") == []


def test_apply_replaces_whole_words_ignoring_case():
    r = {"jet brains": "JetBrains", "pixory": "Pixory"}
    assert apply("Open Jet  Brains and pixory, not pixoryx", r) == "Open JetBrains and Pixory, not pixoryx"


def test_apply_with_nothing_learned_is_a_no_op():
    assert apply("same text", {}) == "same text"


def test_remember_a_word():
    assert parse_remember("Remember Kubernetes.") == ("Kubernetes", None)


def test_remember_a_spelling():
    assert parse_remember("Remember pick story, spelled P-I-X-O-R-Y.") == ("Pixory", "pick story")
    assert parse_remember("remember Shivam spelled S H I V A M") == ("Shivam", None)  # heard right already


def test_ordinary_dictation_is_not_a_remember_command():
    assert parse_remember("I remember the meeting") is None
    assert parse_remember("Remember") is None


def test_learn_updates_vocabulary_and_replacements_without_duplicates():
    s = {"vocabulary": ["pixory"], "replacements": {}}
    learn(s, [("pick story", "Pixory"), ("jet brains", "JetBrains")])
    learn(s, [], words=["JetBrains"])
    assert s["vocabulary"] == ["Pixory", "JetBrains"]
    assert s["replacements"] == {"pick story": "Pixory", "jet brains": "JetBrains"}


def test_short_sentences_still_learn():
    assert learn_from_edit("Open jet brains.", "Open JetBrains.") == [("jet brains", "JetBrains")]


def test_changes_of_meaning_are_not_learned_as_mishearings():
    assert learn_from_edit("see you at five", "meet at 6") == []
    assert learn_from_edit("I said teh thing", "I said the thing") == [("teh", "the")]


def test_a_fix_never_fires_on_text_that_is_already_right():
    reps = {"jet": "Jet brains", "teh": "the"}
    assert apply("I use Jet brains daily", reps) == "I use Jet brains daily"   # was "Jet brains brains"
    assert apply("I use jet daily", reps) == "I use Jet brains daily"
    assert apply(apply("teh jet", reps), reps) == "the Jet brains"


def test_stutters_are_not_learned_as_fixes():
    # found by property testing: "pixory pixory" -> "Pixory" kept re-applying to its own result
    assert learn_from_edit("pixory pixory pixory", "pixory Pixory") == [] or \
        all(len(set(o.split())) == len(o.split()) for o, _ in learn_from_edit("pixory pixory pixory", "pixory Pixory"))
