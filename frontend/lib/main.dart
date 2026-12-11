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

  final identifiers = {
    'league_id': TextEditingController(),
    'season': TextEditingController(),
    'home_team_id': TextEditingController(),
    'away_team_id': TextEditingController(),
    'fixture_id': TextEditingController(),
  };

  bool loading = false;
  String? error;
  Map<String, dynamic>? result;

  int? optionalInt(String key) {
    final value = identifiers[key]!.text.trim();
    if (value.isEmpty) return null;

    final parsed = int.tryParse(value);
    if (parsed == null || parsed <= 0) {
      throw Exception('El campo $key debe ser un número entero positivo.');
    }
    return parsed;
  }

  Future<void> analyze() async {
    FocusScope.of(context).unfocus();

    setState(() {
      loading = true;
      error = null;
      result = null;
    });

    try {
      final body = <String, dynamic>{};

      for (final entry in fields.entries) {
        final value = double.tryParse(entry.value.text.trim());

        if (value == null || !value.isFinite || value < 0 || value > 10) {
          throw Exception('Los valores estadísticos deben estar entre 0 y 10.');
        }
        if (entry.key.startsWith('league_') && value <= 0) {
          throw Exception('Los promedios de goles de la liga deben ser mayores que cero.');
        }

        body[entry.key] = value;
      }

      final leagueId = optionalInt('league_id');
      final season = optionalInt('season');
      final homeTeamId = optionalInt('home_team_id');
      final awayTeamId = optionalInt('away_team_id');
      final fixtureId = optionalInt('fixture_id');

      if (fixtureId == null &&
          (leagueId != null || season != null ||
              homeTeamId != null || awayTeamId != null) &&
          (leagueId == null || season == null ||
              homeTeamId == null || awayTeamId == null)) {
        throw Exception(
          'Sin fixture_id debes introducir liga, temporada y los ID de ambos equipos.',
        );
      }

      if ((homeTeamId == null) != (awayTeamId == null)) {
        throw Exception('Debes introducir los dos ID de equipos.');
      }

      if (homeTeamId != null && homeTeamId == awayTeamId) {
        throw Exception('Los equipos deben tener ID diferentes.');
      }

      if ((leagueId == null) != (season == null)) {
        throw Exception('Liga y temporada deben introducirse juntas.');
      }

      if (leagueId != null &&
          (homeTeamId == null || awayTeamId == null)) {
        throw Exception('Para consultar estadísticas de liga necesitas los ID de ambos equipos.');
      }

      if (fixtureId != null &&
          (homeTeamId == null || awayTeamId == null)) {
        throw Exception('Para consultar un partido necesitas los ID de ambos equipos.');
      }

      if (leagueId != null) {
        body['league_id'] = leagueId;
        body['season'] = season;
      }

      if (homeTeamId != null) {
        body['home_team_id'] = homeTeamId;
        body['away_team_id'] = awayTeamId;
      }

      if (fixtureId != null) {
        body['fixture_id'] = fixtureId;
      }

      final response = await http
          .post(
            Uri.parse('http://127.0.0.1:8000/api/v1/football/predict'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode(body),
          )
          .timeout(const Duration(seconds: 60));

      final decoded = jsonDecode(response.body);

      if (response.statusCode != 200) {
        String message = 'Error ${response.statusCode}';

        if (decoded is Map) {
          final detail = decoded['detail'];
          if (detail is Map) {
            message = '${detail['code'] ?? 'error'}: ${detail['message'] ?? detail}';
          } else if (detail != null) {
            message = detail.toString();
          }
        }

        throw Exception(message);
      }

      if (decoded is! Map<String, dynamic>) {
        throw Exception('La respuesta del servidor no tiene el formato esperado.');
      }

      if (!mounted) return;
      setState(() => result = decoded);
    } catch (e) {
      if (!mounted) return;
      setState(() => error = e.toString());
    } finally {
      if (mounted) {
        setState(() => loading = false);
      }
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

  Widget identifierInput(String key, String label) {
    return TextField(
      controller: identifiers[key],
      keyboardType: TextInputType.number,
      decoration: InputDecoration(
        labelText: label,
        hintText: 'Opcional',
        border: const OutlineInputBorder(),
      ),
    );
  }

  Widget probability(String label, dynamic value) {
    if (value is! num || !value.isFinite) {
      return _valueRow(label, value);
    }

    return _valueRow(
      label,
      '${(value * 100).toStringAsFixed(2)}%',
      bold: true,
    );
  }

  Widget _valueRow(String label, dynamic value, {bool bold = false}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(child: Text(label)),
          const SizedBox(width: 12),
          Flexible(
            child: Text(
              value?.toString() ?? 'Sin datos',
              textAlign: TextAlign.end,
              style: TextStyle(
                fontWeight: bold ? FontWeight.bold : FontWeight.normal,
              ),
            ),
          ),
        ],
      ),
    );
  }

  String _formatLabel(String key) {
    return key
        .replaceAll('_', ' ')
        .split(' ')
        .map((word) =>
            word.isEmpty ? word : '${word[0].toUpperCase()}${word.substring(1)}')
        .join(' ');
  }

  Widget _renderData(dynamic value, {String label = ''}) {
    if (value == null) {
      return _valueRow(_formatLabel(label), 'Sin datos');
    }

    if (value is Map) {
      if (value.isEmpty) {
        return _valueRow(_formatLabel(label), 'Sin datos disponibles');
      }

      return Padding(
        padding: const EdgeInsets.only(left: 8, top: 5, bottom: 5),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (label.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(bottom: 5),
                child: Text(
                  _formatLabel(label),
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
              ),
            ...value.entries.map(
              (entry) => _renderData(
                entry.value,
                label: entry.key.toString(),
              ),
            ),
          ],
        ),
      );
    }

    if (value is List) {
      if (value.isEmpty) {
        return _valueRow(_formatLabel(label), 'Sin registros');
      }

      return Padding(
        padding: const EdgeInsets.only(left: 8, top: 5, bottom: 5),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (label.isNotEmpty)
              Text(
                _formatLabel(label),
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
            ...value.asMap().entries.map(
              (entry) => Card(
                margin: const EdgeInsets.symmetric(vertical: 4),
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: _renderData(
                    entry.value,
                    label: 'Registro ${entry.key + 1}',
                  ),
                ),
              ),
            ),
          ],
        ),
      );
    }

    if (value is num && label.toLowerCase().contains('probability')) {
      return probability(_formatLabel(label), value);
    }

    return _valueRow(_formatLabel(label), value);
  }

  Widget _dataCard(String title, dynamic data) {
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 7),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.bold,
              ),
            ),
            const Divider(),
            _renderData(data),
          ],
        ),
      ),
    );
  }

  Widget _sectionTitle(String title) {
    return Padding(
      padding: const EdgeInsets.only(top: 22, bottom: 9),
      child: Text(
        title,
        style: const TextStyle(
          fontSize: 19,
          fontWeight: FontWeight.bold,
        ),
      ),
    );
  }

  @override
  void dispose() {
    for (final controller in fields.values) {
      controller.dispose();
    }
    for (final controller in identifiers.values) {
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

          _sectionTitle('Estadísticas del partido'),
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

          _sectionTitle('Datos reales de API-Football'),
          const Text(
            'Estos campos permiten recuperar estadísticas, alineaciones y bajas. '
            'Déjalos vacíos si deseas realizar únicamente el cálculo estadístico básico.',
            style: TextStyle(color: Colors.grey),
          ),
          const SizedBox(height: 12),
          identifierInput('league_id', 'ID de liga'),
          const SizedBox(height: 10),
          identifierInput('season', 'Temporada (ej. 2024)'),
          const SizedBox(height: 10),
          identifierInput('home_team_id', 'ID del equipo local'),
          const SizedBox(height: 10),
          identifierInput('away_team_id', 'ID del equipo visitante'),
          const SizedBox(height: 10),
          identifierInput('fixture_id', 'ID del partido (fixture)'),

          const SizedBox(height: 20),
          FilledButton.icon(
            onPressed: loading ? null : analyze,
            icon: loading
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.analytics),
            label: Text(
              loading ? 'ANALIZANDO...' : 'ANALIZAR PARTIDO',
            ),
          ),

          if (loading)
            const Padding(
              padding: EdgeInsets.all(15),
              child: Text(
                'Consultando y procesando datos. Esto puede tardar unos segundos.',
                textAlign: TextAlign.center,
              ),
            ),

          if (error != null) ...[
            const SizedBox(height: 18),
            Card(
              color: Colors.red.withValues(alpha: 0.12),
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text(
                  error!,
                  style: const TextStyle(color: Colors.redAccent),
                ),
              ),
            ),
          ],

          if (result != null) ...[
            _sectionTitle('Resultados del análisis'),

            if (goals != null)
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
                      _valueRow('Local', goals['home_expected_goals']),
                      _valueRow('Visitante', goals['away_expected_goals']),
                      const Divider(height: 25),
                      const Text(
                        'Probabilidades del partido',
                        style: TextStyle(fontWeight: FontWeight.bold),
                      ),
                      if (probabilities != null) ...[
                        probability('Victoria local', probabilities['home_win']),
                        probability('Empate', probabilities['draw']),
                        probability(
                          'Victoria visitante',
                          probabilities['away_win'],
                        ),
                      ],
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
                        if (item is Map)
                          _valueRow(
                            item['score']?.toString() ?? 'Marcador',
                            item['probability'] is num
                                ? '${((item['probability'] as num) * 100).toStringAsFixed(2)}%'
                                : 'Sin datos',
                          ),
                    ],
                  ),
                ),
              ),

            _sectionTitle('Mercados colectivos por equipo'),
            _dataCard(
              'Tarjetas, córners y tiros',
              result!['team_markets'],
            ),

            _sectionTitle('Mercados individuales de jugadores'),
            _dataCard(
              'Tiros y tiros a puerta: líneas 1+, 2+ y 3+',
              result!['player_shots_markets'],
            ),

            _sectionTitle('Análisis de equipos y jugadores'),
            _dataCard(
              'Forma, disponibilidad y contexto',
              result!['analysis'],
            ),

            const SizedBox(height: 15),
            const Text(
              'Las probabilidades dependen de la disponibilidad y calidad de los datos. '
              'Los mercados sin historial suficiente deben permanecer sin estimación. '
              'Este análisis no garantiza resultados deportivos.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 11, color: Colors.grey),
            ),
          ],
        ],
      ),
    );
  }
}
