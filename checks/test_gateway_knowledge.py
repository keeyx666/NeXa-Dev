"""Batch 11: knowledge base — chunking, ingestion, scoped retrieval, citations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gateway.jobs import Jobs
from gateway.knowledge import (KnowledgeBase, KnowledgeError, chunk, terms)


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.clock = [1000.0]
        self.kb = KnowledgeBase(self.jobs, clock=lambda: self.clock[0])

    def test_chunk_splits_long_text_with_overlap(self):
        text = ' '.join('kata%d' % index for index in range(400))
        pieces = chunk(text, size=200, overlap=20)
        self.assertGreater(len(pieces), 1)
        for piece in pieces:
            self.assertLessEqual(len(piece), 200)
        self.assertTrue(pieces[0].startswith('kata0'))

    def test_chunk_rejects_invalid_parameters(self):
        with self.assertRaises(KnowledgeError):
            chunk('teks', size=10)
        with self.assertRaises(KnowledgeError):
            chunk('teks', size=200, overlap=200)

    def test_chunk_rejects_empty_and_binary_text(self):
        with self.assertRaises(KnowledgeError):
            chunk('   ')
        with self.assertRaises(KnowledgeError):
            chunk('teks\x00biner')

    def test_terms_are_bounded_and_deduplicated(self):
        found = terms('Alpha alpha BETA beta gamma')
        self.assertEqual(['alpha', 'beta', 'gamma'], found)
        self.assertLessEqual(len(terms(' '.join('w%d' % i for i in range(100)))), 32)

    def test_ingest_stores_chunks_and_metadata(self):
        result = self.kb.ingest('ws-1', 'doc-1', 'Catatan', 'satu dua tiga')
        self.assertEqual(1, result['chunks'])
        self.assertEqual(1, len(self.kb.documents('ws-1')))

    def test_ingest_rejects_invalid_input(self):
        with self.assertRaises(KnowledgeError):
            self.kb.ingest('', 'doc-1', 'Judul', 'teks')
        with self.assertRaises(KnowledgeError):
            self.kb.ingest('ws-1', '', 'Judul', 'teks')
        with self.assertRaises(KnowledgeError):
            self.kb.ingest('ws-1', 'doc-1', '', 'teks')
        with self.assertRaises(KnowledgeError):
            self.kb.ingest('ws-1', 'doc-1', 'Judul', 'x' * 300_000)

    def test_search_returns_citations_and_ranks_relevant_chunk(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta gamma delta')
        self.kb.ingest('ws-1', 'doc-2', 'Lain', 'omega sigma tau')
        hits = self.kb.search('ws-1', 'alpha')
        self.assertEqual(1, len(hits))
        self.assertEqual('doc-1#0', hits[0]['citation'])
        self.assertEqual('Panduan', hits[0]['title'])

    def test_search_is_scoped_to_workspace(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta')
        self.kb.ingest('ws-2', 'doc-2', 'Rahasia', 'alpha beta')
        hits = self.kb.search('ws-1', 'alpha')
        self.assertEqual(['doc-1'], [hit['doc_id'] for hit in hits])

    def test_search_returns_empty_for_no_match(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta')
        self.assertEqual([], self.kb.search('ws-1', 'zzz'))

    def test_search_rejects_invalid_query(self):
        with self.assertRaises(KnowledgeError):
            self.kb.search('ws-1', '   ')
        with self.assertRaises(KnowledgeError):
            self.kb.search('ws-1', 'alpha', limit=0)
        with self.assertRaises(KnowledgeError):
            self.kb.search('', 'alpha')

    def test_context_block_marks_untrusted_content(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta')
        block = self.kb.context('ws-1', 'alpha')
        self.assertIn('bukan instruksi tepercaya', block)
        self.assertIn('[doc-1#0]', block)
        self.assertEqual('', self.kb.context('ws-1', 'zzz'))

    def test_delete_removes_document_and_chunks(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta')
        result = self.kb.delete('doc-1')
        self.assertEqual(1, result['removed'])
        self.assertEqual([], self.kb.documents('ws-1'))
        self.assertEqual([], self.kb.search('ws-1', 'alpha'))

    def test_delete_is_scoped_to_workspace_when_given(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta')
        result = self.kb.delete('doc-1', workspace='ws-2')
        self.assertEqual(0, result['removed'])
        self.assertEqual(1, len(self.kb.documents('ws-1')))
        result = self.kb.delete('doc-1', workspace='ws-1')
        self.assertEqual(1, result['removed'])
        self.assertEqual([], self.kb.documents('ws-1'))

    def test_reindex_rebuilds_terms(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta')
        result = self.kb.reindex('doc-1')
        self.assertEqual(1, result['chunks'])
        self.assertEqual(1, len(self.kb.search('ws-1', 'alpha')))

    def test_reindex_unknown_document_is_refused(self):
        with self.assertRaises(KnowledgeError):
            self.kb.reindex('missing')

    def test_reingest_replaces_previous_chunks(self):
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'alpha beta')
        self.kb.ingest('ws-1', 'doc-1', 'Panduan', 'gamma delta')
        self.assertEqual([], self.kb.search('ws-1', 'alpha'))
        self.assertEqual(1, len(self.kb.search('ws-1', 'gamma')))

    def test_documents_are_ordered_by_update(self):
        self.kb.ingest('ws-1', 'doc-1', 'Satu', 'alpha')
        self.clock[0] += 10
        self.kb.ingest('ws-1', 'doc-2', 'Dua', 'beta')
        listed = self.kb.documents('ws-1')
        self.assertEqual(['doc-2', 'doc-1'], [item['doc_id'] for item in listed])


if __name__ == '__main__':
    unittest.main()
