import pstats, sys
prof_path = r'C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\profile_baseline.prof'
try:
    p = pstats.Stats(prof_path)
    p.strip_dirs().sort_stats('cumulative').print_stats(20)
except Exception as e:
    print('Error loading profile:', e)
