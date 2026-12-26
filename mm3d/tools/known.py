"""answers of the slow shape searches, kept in known.pkl. A search that is not in it runs, and its answer goes to $KNOWN/<process>.pkl"""
import atexit, os, pickle
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'known.pkl')
have = pickle.load(open(HERE, 'rb')) if os.path.exists(HERE) else {}; new = {}


def known(key, search):
    if key not in have: have[key] = new[key] = search()
    return have[key]


@atexit.register
def keep():
    if new and os.environ.get('KNOWN'): pickle.dump(new, open('%s/%d.pkl' % (os.environ['KNOWN'], os.getpid()), 'wb'))
