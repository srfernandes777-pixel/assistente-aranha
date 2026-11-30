import os, sys
from collections import OrderedDict, defaultdict
def f(x):
    if x == None:
        try:
            data = open("a.txt").read()
        except:
            pass
    return sorted(x)[0], defaultdict(int)
