"""Actual pinned SDK parsing at the custom engine boundary; no network calls."""
import json
import unittest

from rasa.api.voice.asr.v1.deepgram import DeepgramFluxASRConfig
from rasa.api.voice.asr.v1.events import NewTranscript
from rasa.api.voice.v1.audio import AudioEncoding, AudioFormat
from voice_privacy import OptOutASR


class FinalTranscriptTests(unittest.TestCase):
    def engine(self):
        config = DeepgramFluxASRConfig(
            language_map={"en": {"model": "flux-general-en"}},
        )
        return OptOutASR("en", AudioFormat(AudioEncoding.LINEAR, 16, 16000), config)

    def frame(self,event,text='',turn=0):
        return {'type':'TurnInfo','request_id':'fictional-request','turn_index':turn,
                'event':event,'transcript':text}

    def test_final_only_short_reply_reaches_sdk_once(self):
        for encode in (lambda value:value,json.dumps,lambda value:json.dumps(value).encode()):
            with self.subTest(encode=encode):
                engine=self.engine()
                self.assertIsNone(engine.engine_event_to_asr_event(encode(self.frame('StartOfTurn','Yes.'))))
                with self.assertLogs('voice_privacy',level='INFO') as logs:
                    final=engine.engine_event_to_asr_event(encode(self.frame('EndOfTurn','Yes.')))
                self.assertNotIn('Yes.',str(logs.output))
                self.assertNotIn('fictional-request',str(logs.output))
                self.assertIsInstance(final,NewTranscript)
                self.assertEqual(final.text,'Yes.')
                self.assertIsNone(engine.engine_event_to_asr_event(encode(self.frame('EndOfTurn','Yes.'))))

    def test_final_text_supersedes_interim_without_rewriting_it(self):
        engine=self.engine()
        engine.engine_event_to_asr_event(self.frame('StartOfTurn'))
        engine.engine_event_to_asr_event(self.frame('Update','Yeah.'))
        final=engine.engine_event_to_asr_event(self.frame('EndOfTurn','Yes.'))
        self.assertEqual(final.text,'Yes.')
        self.assertIsNone(engine.engine_event_to_asr_event(self.frame('EndOfTurn','Yes.')))

    def test_empty_turn_never_creates_confirmation_and_later_turn_still_arrives(self):
        engine=self.engine()
        engine.engine_event_to_asr_event(self.frame('StartOfTurn'))
        engine.engine_event_to_asr_event(self.frame('Update','Yes.'))
        self.assertIsNone(engine.engine_event_to_asr_event(self.frame('EndOfTurn')))
        engine.engine_event_to_asr_event(self.frame('StartOfTurn',turn=1))
        final=engine.engine_event_to_asr_event(self.frame('EndOfTurn','No.',turn=1))
        self.assertEqual(final.text,'No.')
        self.assertIsNone(engine.engine_event_to_asr_event(self.frame('EndOfTurn','Yes.',turn=0)))
