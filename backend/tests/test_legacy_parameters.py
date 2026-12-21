import inspect
import unittest

from core.compatibility import legacy_parameters


class LegacyParametersTest(unittest.IsolatedAsyncioTestCase):
    def test_legacy_and_current_keywords(self):
        @legacy_parameters(yol="path")
        def read(path):
            return path

        self.assertEqual(read(yol="old"), "old")
        self.assertEqual(read(path="new"), "new")
        with self.assertRaises(TypeError):
            read(path="new", yol="old")
        self.assertEqual(list(inspect.signature(read).parameters), ["path"])

    async def test_async_function_remains_a_coroutine(self):
        @legacy_parameters(ad="name")
        async def read(name):
            return name

        self.assertTrue(inspect.iscoroutinefunction(read))
        self.assertEqual(await read(ad="old"), "old")
        self.assertEqual(await read(name="new"), "new")
