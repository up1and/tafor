import os
import sys

def basedir():
    if hasattr(sys, '_MEIPASS'):
        return os.path.abspath(os.path.dirname(sys.argv[0]))

    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

root = basedir()

translator = None

def translate(context, text):
    """`context` is the lookup key and must start with a capital letter"""
    if translator is None:
        return text
    return translator(context, text)

def setTranslator(fn):
    global translator
    translator = fn
