# -*- coding: utf-8 -*-
# Copyright 2026, CS GROUP - France, https://www.cs-soprasteria.com/
#
# This file is part of EODAG project
#     https://www.github.com/CS-SI/EODAG
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import unittest

from eodag.utils.free_text_search import _tokenize, compile_free_text_query


class TestFreeTextSearch(unittest.TestCase):
    def test_tokenize_preserves_operator_prefixed_words(self):
        self.assertEqual(_tokenize("ORBIT"), ["ORBIT"])
        self.assertEqual(_tokenize("ORAS5"), ["ORAS5"])
        self.assertEqual(_tokenize("ANDES"), ["ANDES"])
        self.assertEqual(_tokenize("NOTEBOOK"), ["NOTEBOOK"])
        self.assertEqual(_tokenize("OR*"), ["OR*"])
        self.assertEqual(
            _tokenize("SENTINEL AND ORBIT"),
            ["SENTINEL", "AND", "ORBIT"],
        )

    def test_tokenize_operators_adjacent_to_delimiters(self):
        self.assertEqual(
            _tokenize("NOT(ORBIT OR ANDES)"),
            ["NOT", "(", "ORBIT", "OR", "ANDES", ")"],
        )
        self.assertEqual(
            _tokenize('(foo)AND"bar"'),
            ["(", "FOO", ")", "AND", '"bar"'],
        )

    def test_compile_operator_prefixed_terms(self):
        orbit_query = compile_free_text_query("ORBIT")
        self.assertTrue(orbit_query({"title": "Relative orbit data"}))
        self.assertFalse(orbit_query({"title": "Surface reflectance"}))

        andes_query = compile_free_text_query("ANDES")
        self.assertTrue(andes_query({"description": "Andes mountains"}))
        self.assertFalse(andes_query({"description": "Alps mountains"}))

        note_query = compile_free_text_query("NOTEBOOK")
        self.assertTrue(note_query({"description": "Example notebook"}))
        self.assertFalse(note_query({"description": "Unrelated entry"}))

        combined_query = compile_free_text_query("SENTINEL AND NOT ORBIT")
        self.assertTrue(combined_query({"title": "Sentinel imagery"}))
        self.assertFalse(combined_query({"title": "Sentinel orbit file"}))
