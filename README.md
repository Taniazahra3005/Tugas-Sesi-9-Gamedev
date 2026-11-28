Hasil Output

Benchmark: 100 episode x 300 tick (seed dunia sama untuk semua agen)

Agen             Survive%  Avg Tick  Avg HP  Avg Kill  Avg Dmg
--------------------------------------------------------------
Decision Tree       82.0%     281.9    49.3     17.62    205.0
Behaviour Tree      82.0%     281.9    49.3     17.62    205.0
Fuzzy Logic         98.0%     296.2    49.2     25.53    246.7
Markov System       85.0%     280.6    75.2     21.10    257.8

Distribusi stasioner Markov (matriks dasar, perilaku jangka panjang):
  Melawan musuh         8.2%
  Kabur                 7.2%
  Makan                12.2%
  Istirahat            20.4%
  Cari makanan         21.1%
  Kumpulkan material   20.1%
  Berjaga/Diam         10.8%
