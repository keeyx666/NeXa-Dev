import unittest

from gateway.jobs import ProviderUnavailable
from gateway.provider_router import OwnerModels
from gateway.universal import FLAGSHIP_MODEL, FlagshipProvider, flagship_members


class _Stub:
    def __init__(self, name, answer, fail=False):
        self.name = name
        self.answer = answer
        self.fail = fail
        self.calls = []
        self._approved = frozenset({name.lower().replace(' ', '-') + '/flagship-uji'})

    def generate(self, model, messages, **kwargs):
        self.calls.append((model, messages))
        if self.fail:
            raise ProviderUnavailable
        return self.answer


class FlagshipProviderTests(unittest.TestCase):
    def members(self):
        return flagship_members([
            ('Claude', _Stub('Claude', 'Jawaban Claude')),
            ('Gemini', _Stub('Gemini', 'Jawaban Gemini')),
            ('DeepSeek', _Stub('DeepSeek', 'Jawaban DeepSeek')),
            ('Grok', _Stub('Grok', 'Jawaban Grok')),
            ('Qwen lokal', _Stub('Qwen', 'Jawaban Qwen')),
        ])

    def test_satu_model_flagship_menggabungkan_kelima_provider(self):
        provider = FlagshipProvider(self.members())
        self.assertEqual({'flagship/flagship'}, set(provider.active_models()))
        text = provider.generate(FLAGSHIP_MODEL, [{'role': 'user', 'content': 'halo'}])
        for label, answer in (('Claude', 'Jawaban Claude'), ('Gemini', 'Jawaban Gemini'),
                              ('DeepSeek', 'Jawaban DeepSeek'), ('Grok', 'Jawaban Grok'),
                              ('Qwen lokal', 'Jawaban Qwen')):
            self.assertIn(label, text)
            self.assertIn(answer, text)

    def test_provider_gagal_tetap_menjawab_sisanya(self):
        members = flagship_members([
            ('Claude', _Stub('Claude', 'Jawaban Claude')),
            ('Gemini', _Stub('Gemini', '', fail=True)),
            ('DeepSeek', _Stub('DeepSeek', 'Jawaban DeepSeek')),
        ])
        text = FlagshipProvider(members).generate(FLAGSHIP_MODEL, [{'role': 'user', 'content': 'x'}])
        self.assertIn('Jawaban Claude', text)
        self.assertIn('Jawaban DeepSeek', text)
        self.assertIn('provider tidak tersedia', text)

    def test_semua_provider_gagal_melempar_provider_unavailable(self):
        members = flagship_members([('Claude', _Stub('Claude', '', fail=True))])
        with self.assertRaises(ProviderUnavailable):
            FlagshipProvider(members).generate(FLAGSHIP_MODEL, [{'role': 'user', 'content': 'x'}])

    def test_model_lain_ditolak(self):
        provider = FlagshipProvider(self.members())
        with self.assertRaises(PermissionError):
            provider.generate('claude/claude-sonnet-4-5', [{'role': 'user', 'content': 'x'}])

    def test_owner_models_hanya_memilih_adapter_flagship_untuk_model_flagship(self):
        primary = _Stub('primary', 'tidak boleh dipakai')
        provider = FlagshipProvider(self.members())
        router = OwnerModels(primary, None, fallback=[(provider, '')])
        text = router.generate(FLAGSHIP_MODEL, [{'role': 'user', 'content': 'x'}])
        self.assertIn('Jawaban Claude', text)
        self.assertEqual([], primary.calls)


if __name__ == '__main__':
    unittest.main()
