import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

void main() => runApp(const PredictorApp());

class PredictorApp extends StatelessWidget {
  const PredictorApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'Predictor Deportivo IA',
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(
          seedColor: Colors.green,
          brightness: Brightness.dark,
        ),
        useMaterial3: true,
      ),
      home: const FootballScreen(),
    );
  }
}

class FootballScreen extends StatefulWidget {
  const FootballScreen({super.key});

  @override
  State<FootballScreen> createState() => _FootballScreenState();
}

class _FootballScreenState extends State<FootballScreen> {
  final fields = {
    'home_attack_avg': TextEditingController(text: '1.5'),
    'home_defense_avg': TextEditingController(text: '1.0'),
    'away_attack_avg': TextEditingController(text: '1.2'),
    'away_defense_avg': TextEditingController(text: '1.1'),
    'league_home_avg': TextEditingController(text: '1.4'),
    'league_away_avg': TextEditingController(text: '1.1'),
  };

  bool loading = false;
  String? error;
  Map<String, dynamic>? result;

  Future<void> analyze() async {
    setState(() {
      loading = true;
      error = null;
      result = null;
    });

    try {
      final body = <String, dynamic>{};

      for (final entry in fields.entries) {
        final value = double.tryParse(entry.value.text.trim());
        if (value == null || value < 0) {
          throw Exception('Revisa los valores estadísticos.');
        }
        body[entry.key] = value;
      }

      final response = await http.post(
        Uri.parse('http://127.0.0.1:8000/api/v1/football/predict'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(body),
      ).timeout(const Duration(seconds: 20));

      if (response.statusCode != 200) {
        throw Exception('Error ${response.statusCode}: ${response.body}');
      }

      setState(() {
        result = jsonDecode(response.body) as Map<String, dynamic>;
      });
    } catch (e) {
      setState(() => error = e.toString());
    } finally {
      setState(() => loading = false);
    }
  }

  Widget input(String key, String label) {
    return TextField(
      controller: fields[key],
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
      ),
    );
  }

  Widget probability(String label, dynamic value) {
    final percentage = (value as num).toDouble() * 100;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label),
          Text(
            '${percentage.toStringAsFixed(2)}%',
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
        ],
      ),
    );
  }

  @override
  void dispose() {
    for (final controller in fields.values) {
      controller.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final probabilities =
        result?['match_probabilities'] as Map<String, dynamic>?;
    final goals = result?['expected_goals'] as Map<String, dynamic>?;
    final scores = result?['most_likely_scores'] as List<dynamic>?;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Predictor Deportivo IA'),
        centerTitle: true,
      ),
      body: ListView(
        padding: const EdgeInsets.all(18),
        children: [
          const Icon(Icons.sports_soccer, size: 65, color: Colors.green),
          const Text(
            'ANÁLISIS DE FÚTBOL',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 23, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 22),
          const Text(
            'Estadísticas del partido',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 12),
          input('home_attack_avg', 'Ataque del local'),
          const SizedBox(height: 10),
          input('home_defense_avg', 'Defensa del local'),
          const SizedBox(height: 10),
          input('away_attack_avg', 'Ataque del visitante'),
          const SizedBox(height: 10),
          input('away_defense_avg', 'Defensa del visitante'),
          const SizedBox(height: 10),
          input('league_home_avg', 'Promedio de goles local de la liga'),
          const SizedBox(height: 10),
          input('league_away_avg', 'Promedio de goles visitante de la liga'),
          const SizedBox(height: 18),
          FilledButton.icon(
            onPressed: loading ? null : analyze,
            icon: loading
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.analytics),
            label: Text(loading ? 'Analizando...' : 'ANALIZAR PARTIDO'),
          ),
          if (error != null) ...[
            const SizedBox(height: 18),
            Text(error!, style: const TextStyle(color: Colors.redAccent)),
          ],
          if (result != null) ...[
            const SizedBox(height: 25),
            const Text(
              'RESULTADOS DEL ANÁLISIS',
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    const Text(
                      'Goles esperados',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 10),
                    Text('Local: ${goals!['home_expected_goals']}'),
                    Text('Visitante: ${goals['away_expected_goals']}'),
                    const Divider(height: 25),
                    const Text(
                      'Probabilidades del partido',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    probability('Victoria local', probabilities!['home_win']),
                    probability('Empate', probabilities['draw']),
                    probability('Victoria visitante', probabilities['away_win']),
                  ],
                ),
              ),
            ),
            if (scores != null)
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Marcadores más probables',
                        style: TextStyle(fontWeight: FontWeight.bold),
                      ),
                      for (final item in scores)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 5),
                          child: Text(
                            '${item['score']} — ${((item['probability'] as num) * 100).toStringAsFixed(2)}%',
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            const Text(
              'Predicción estadística orientativa. No garantiza resultados deportivos.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 11, color: Colors.grey),
            ),
          ],
        ],
      ),
    );
  }
}
