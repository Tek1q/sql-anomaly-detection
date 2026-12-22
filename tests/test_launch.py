import unittest
from unittest.mock import patch
import app


class LaunchTests(unittest.TestCase):
    def assert_launch(self, argv, address):
        with patch('sys.argv', ['app.py', *argv]), patch('app.HTTPServer') as server, \
                patch('app.Timer') as timer, patch('builtins.print'):
            app.main()
            self.assertEqual(server.call_args.args[0], (address, 8765))
            timer.assert_not_called()

    def test_local(self):
        self.assert_launch(['--no-browser'], '127.0.0.1')

    def test_container(self):
        self.assert_launch(['--container', '--no-browser'], '0.0.0.0')
