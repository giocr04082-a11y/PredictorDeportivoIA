import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const String backendBaseUrl = 'http://127.0.0.1:8000';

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
          seedColor: const Color(0xFFD6AD60),
          brightness: Brightness.dark,
        ).copyWith(
          primary: const Color(0xFFD6AD60),
          secondary: const Color(0xFF3976B9),
          surface: const Color(0xFF102139),
        ),
        scaffoldBackgroundColor: const Color(0xFF081426),
        cardTheme: CardThemeData(
          color: const Color(0xFF102139),
          elevation: 2,
          margin: const EdgeInsets.symmetric(vertical: 7),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: Color(0xFF081426),
          foregroundColor: Colors.white,
          centerTitle: true,
        ),
        useMaterial3: true,
      ),
      home: const AppShell(),
    );
  }
}


class AppShell extends StatefulWidget {
  const AppShell({super.key});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int selectedSection = 0;
  int selectedSport = 0;

  bool _loadingMatches = false;
  String? _matchesError;
  List<dynamic> _footballMatches = [];

  @override
  void initState() {
    super.initState();
    _loadFootballMatches();
  }

  String _todayDate() {
    final now = DateTime.now();
    return "${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}";
  }

  Future<void> _loadFootballMatches() async {
    setState(() {
      _loadingMatches = true;
      _matchesError = null;
    });

    try {
      final uri = Uri.parse(
        '$backendBaseUrl/api/v1/football/matches?date=${_todayDate()}&source=espn',
      );
      final response = await http.get(uri).timeout(
        const Duration(seconds: 30),
      );

      if (response.statusCode != 200) {
        throw Exception('Error HTTP ${response.statusCode}');
      }

      final data = jsonDecode(response.body);
      if (data is! Map || data['response'] is! List) {
        throw Exception('Respuesta inesperada del servidor');
      }

      if (!mounted) return;
      setState(() {
        _footballMatches = data['response'] as List<dynamic>;
        _loadingMatches = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _matchesError = e.toString();
        _loadingMatches = false;
      });
    }
  }

  String _matchStatusLabel(String code, dynamic elapsed) {
    final minute = elapsed == null ? '' : ' · $elapsed’';
    if (code == 'LIVE' || code == '1H' || code == '2H' || code == 'ET' || code == 'P') {
      return 'EN VIVO$minute';
    }
    if (code == 'HT' || code == 'BT') return 'DESCANSO';
    if (code == 'FT' || code == 'AET' || code == 'PEN') return 'FINALIZADO';
    if (code == 'NS' || code == 'TBD') return 'POR COMENZAR';
    if (code == 'PST') return 'POSPUESTO';
    if (code == 'CANC') return 'CANCELADO';
    if (code == 'SUSP') return 'SUSPENDIDO';
    if (code == 'INT') return 'INTERRUMPIDO';
    if (code == 'ABD') return 'ABANDONADO';
    if (code == 'AWD') return 'RESUELTO POR DECISIÓN';
    if (code == 'WO') return 'INCOMPARECENCIA';
    return code.isEmpty ? 'ESTADO NO DISPONIBLE' : code;
  }

  Widget _teamLogo(dynamic url) {
    final logo = url?.toString() ?? '';

    if (!logo.startsWith('https://')) {
      return const Icon(
        Icons.shield_outlined,
        size: 30,
        color: Colors.white38,
      );
    }

    return Image.network(
      logo,
      width: 30,
      height: 30,
      fit: BoxFit.contain,
      errorBuilder: (context, error, stackTrace) {
        return const Icon(
          Icons.shield_outlined,
          size: 30,
          color: Colors.white38,
        );
      },
    );
  }

  Widget _footballMatchCard(dynamic match) {
    final m = match is Map ? match : <dynamic, dynamic>{};
    final fixture = m['fixture'] is Map ? m['fixture'] as Map : {};
    final league = m['league'] is Map ? m['league'] as Map : {};
    final teams = m['teams'] is Map ? m['teams'] as Map : {};
    final goals = m['goals'] is Map ? m['goals'] as Map : {};
    final home = teams['home'] is Map ? teams['home'] as Map : {};
    final away = teams['away'] is Map ? teams['away'] as Map : {};
    final status = fixture['status'] is Map ? fixture['status'] as Map : {};
    final elapsed = status['elapsed'];
    final shortStatus = status['short']?.toString() ?? '';
    final date = fixture['date']?.toString() ?? '';
    final localDate = DateTime.tryParse(date)?.toLocal();
    final time = localDate == null
        ? 'Hora pendiente'
        : '${localDate.hour.toString().padLeft(2, '0')}:${localDate.minute.toString().padLeft(2, '0')}';
    final homeGoals = goals['home'];
    final awayGoals = goals['away'];
    final played = homeGoals != null && awayGoals != null;

    return InkWell(
      onTap: () => openFootballAnalyzer(
        match: Map<String, dynamic>.from(m),
      ),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${league['name'] ?? 'Competición'} · ${league['country'] ?? ''}',
                style: const TextStyle(color: Colors.white60, fontSize: 12),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: Row(
                      children: [
                        _teamLogo(home['logo']),
                        const SizedBox(width: 7),
                        Expanded(
                          child: Text(
                            home['name']?.toString() ?? 'Local',
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontWeight: FontWeight.bold),
                          ),
                        ),
                    ],
                  ),
                ),
                Text(
                  played ? '$homeGoals - $awayGoals' : time,
                  style: const TextStyle(
                    color: Color(0xFFD6AD60),
                    fontWeight: FontWeight.bold,
                    fontSize: 17,
                  ),
                ),
                Expanded(
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          away['name']?.toString() ?? 'Visitante',
                          textAlign: TextAlign.end,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontWeight: FontWeight.bold),
                        ),
                      ),
                      const SizedBox(width: 7),
                      _teamLogo(away['logo']),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              _matchStatusLabel(shortStatus, elapsed),
              style: const TextStyle(color: Colors.white54, fontSize: 11),
            ),
            ],
          ),
        ),
      ),
    );
  }

  Widget footballMatchesSection() {
    if (_loadingMatches) {
      return const Padding(
        padding: EdgeInsets.all(28),
        child: Center(child: CircularProgressIndicator()),
      );
    }

    if (_matchesError != null) {
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              Text('No se pudieron cargar los partidos: $_matchesError'),
              const SizedBox(height: 10),
              OutlinedButton.icon(
                onPressed: _loadFootballMatches,
                icon: const Icon(Icons.refresh),
                label: const Text('Reintentar'),
              ),
            ],
          ),
        ),
      );
    }

    if (_footballMatches.isEmpty) {
      return const Card(
        child: Padding(
          padding: EdgeInsets.all(18),
          child: Text('No hay partidos de fútbol disponibles para hoy.'),
        ),
      );
    }

    return Column(
      children: [
        for (final match in _footballMatches) _footballMatchCard(match),
        Align(
          alignment: Alignment.centerRight,
          child: TextButton.icon(
            onPressed: _loadFootballMatches,
            icon: const Icon(Icons.refresh),
            label: const Text('Actualizar partidos'),
          ),
        ),
        OutlinedButton.icon(
          onPressed: openFootballAnalyzer,
          icon: const Icon(Icons.psychology),
          label: const Text('Analizar un partido'),
        ),
      ],
    );
  }


  final List<String> sports = [
    'Todos',
    'Fútbol',
    'NFL',
    'Baloncesto',
    'Béisbol',
    'Tenis',
  ];

  final List<IconData> sportIcons = [
    Icons.public,
    Icons.sports_soccer,
    Icons.sports_football,
    Icons.sports_basketball,
    Icons.sports_baseball,
    Icons.sports_tennis,
  ];

  final List<String> sections = [
    'Partidos',
    'Ligas',
    'Favoritos',
    'Centro IA',
    'Historial',
    'Ajustes',
  ];

  void openSection(int index) {
    Navigator.pop(context);
    setState(() => selectedSection = index);
  }

  void openFootballAnalyzer({Map<String, dynamic>? match}) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => FootballScreen(match: match),
      ),
    );
  }

  Widget sportCard(int index) {
    final name = sports[index];
    final isFootball = index == 1;

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  sportIcons[index],
                  color: const Color(0xFFD6AD60),
                  size: 27,
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    name,
                    style: const TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              isFootball
                  ? 'Consulta el módulo de análisis y predicción de fútbol.'
                  : 'Sección preparada para integrar partidos, estadísticas y modelos de este deporte.',
              style: const TextStyle(color: Colors.white70),
            ),
            if (isFootball) ...[
              const SizedBox(height: 14),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  onPressed: openFootballAnalyzer,
                  icon: const Icon(Icons.analytics),
                  label: const Text('ABRIR ANALIZADOR DE FÚTBOL'),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget matchesPage() {
    final indexes = selectedSport == 0
        ? [1, 2, 3, 4, 5]
        : [selectedSport];

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          'PARTIDOS DEL DÍA',
          style: TextStyle(
            fontSize: 23,
            fontWeight: FontWeight.bold,
          ),
        ),
        const SizedBox(height: 5),
        const Text(
          'Centro deportivo de análisis y estadísticas',
          style: TextStyle(color: Colors.white60),
        ),
        const SizedBox(height: 18),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: List.generate(sports.length, (index) {
              return Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(
                  avatar: Icon(sportIcons[index], size: 17),
                  label: Text(sports[index]),
                  selected: selectedSport == index,
                  onSelected: (_) {
                    setState(() => selectedSport = index);
                  },
                ),
              );
            }),
          ),
        ),
        const SizedBox(height: 12),
        if (selectedSport == 0)
          Card(
            color: const Color(0xFF172B45),
            child: const Padding(
              padding: EdgeInsets.all(14),
              child: Row(
                children: [
                  Icon(Icons.info_outline, color: Color(0xFFD6AD60)),
                  SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'Vista general de los deportes. Los partidos reales de fútbol ya están conectados.',
                      style: TextStyle(color: Colors.white70),
                    ),
                  ),
                ],
              ),
            ),
          ),
        if (selectedSport == 0 || selectedSport == 1)
          footballMatchesSection(),
        for (final index in indexes)
          if (index != 1) sportCard(index),
      ],
    );
  }

  Widget sectionPage() {
    final icons = [
      Icons.calendar_today,
      Icons.emoji_events,
      Icons.star,
      Icons.psychology,
      Icons.history,
      Icons.settings,
    ];

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icons[selectedSection],
              size: 58,
              color: const Color(0xFFD6AD60),
            ),
            const SizedBox(height: 18),
            Text(
              sections[selectedSection].toUpperCase(),
              style: const TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 10),
            const Text(
              'Sección creada. Su funcionalidad se integrará en las siguientes etapas del frontend.',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.white60),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text(
          'PREDICTOR DEPORTIVO IA',
          style: TextStyle(
            fontWeight: FontWeight.bold,
            letterSpacing: 0.5,
          ),
        ),
        leading: Builder(
          builder: (context) => IconButton(
            icon: const Icon(Icons.menu),
            onPressed: () => Scaffold.of(context).openDrawer(),
          ),
        ),
      ),
      drawer: NavigationDrawer(
        selectedIndex: selectedSection,
        onDestinationSelected: openSection,
        children: [
          const Padding(
            padding: EdgeInsets.fromLTRB(28, 24, 16, 16),
            child: Text(
              'MENÚ PRINCIPAL',
              style: TextStyle(
                fontWeight: FontWeight.bold,
                color: Color(0xFFD6AD60),
              ),
            ),
          ),
          for (int i = 0; i < sections.length; i++)
            NavigationDrawerDestination(
              icon: Icon([
                Icons.calendar_today,
                Icons.emoji_events,
                Icons.star,
                Icons.psychology,
                Icons.history,
                Icons.settings,
              ][i]),
              label: Text(sections[i]),
            ),
        ],
      ),
      body: selectedSection == 0 ? matchesPage() : sectionPage(),
      bottomNavigationBar: NavigationBar(
        selectedIndex: selectedSection < 4 ? selectedSection : 3,
        onDestinationSelected: (index) {
          setState(() => selectedSection = index);
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.sports),
            label: 'Partidos',
          ),
          NavigationDestination(
            icon: Icon(Icons.emoji_events),
            label: 'Ligas',
          ),
          NavigationDestination(
            icon: Icon(Icons.star),
            label: 'Favoritos',
          ),
          NavigationDestination(
            icon: Icon(Icons.psychology),
            label: 'Centro IA',
          ),
        ],
      ),
    );
  }
}

class FootballScreen extends StatefulWidget {
  final Map<String, dynamic>? match;

  const FootballScreen({super.key, this.match});

  @override
  State<FootballScreen> createState() => _FootballScreenState();
}

class _FootballScreenState extends State<FootballScreen> {
  bool get isEspnMatch =>
      widget.match?['provider']?.toString().toLowerCase() == 'espn';

  @override
  void initState() {
    super.initState();

    final match = widget.match;
    if (match == null || isEspnMatch) return;

    final fixture = match['fixture'] is Map
        ? Map<String, dynamic>.from(match['fixture'] as Map)
        : <String, dynamic>{};

    final league = match['league'] is Map
        ? Map<String, dynamic>.from(match['league'] as Map)
        : <String, dynamic>{};

    final teams = match['teams'] is Map
        ? Map<String, dynamic>.from(match['teams'] as Map)
        : <String, dynamic>{};

    final home = teams['home'] is Map
        ? Map<String, dynamic>.from(teams['home'] as Map)
        : <String, dynamic>{};

    final away = teams['away'] is Map
        ? Map<String, dynamic>.from(teams['away'] as Map)
        : <String, dynamic>{};

    identifiers['fixture_id']!.text =
        fixture['id']?.toString() ?? '';
    identifiers['league_id']!.text =
        league['id']?.toString() ?? '';
    identifiers['season']!.text =
        league['season']?.toString() ?? '';
    identifiers['home_team_id']!.text =
        home['id']?.toString() ?? '';
    identifiers['away_team_id']!.text =
        away['id']?.toString() ?? '';
  }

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
    if (isEspnMatch) {
      setState(() {
        loading = false;
        result = null;
        error = 'El análisis predictivo de este partido aún no está disponible. '
            'Faltan estadísticas históricas verificadas de ESPN.';
      });
      return;
    }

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
            Uri.parse('$backendBaseUrl/api/v1/football/predict'),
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
      if (label.toLowerCase() == 'probabilities') {
        return Padding(
          padding: const EdgeInsets.only(left: 8, top: 5, bottom: 5),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: value.entries.map((entry) {
              final metricLabel =
                  entry.key.toString().replaceAll('_plus', '+');
              final raw = entry.value;

              if (raw is num &&
                  raw.isFinite &&
                  raw >= 0 &&
                  raw <= 1) {
                return probability(metricLabel, raw);
              }

              return _valueRow(metricLabel, 'Sin datos');
            }).toList(),
          ),
        );
      }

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


  Widget _playerShotsSection(dynamic data) {
    if (data is! Map || data.isEmpty) {
      return _dataCard('Mercados individuales', data);
    }

    final children = <Widget>[];

    for (final side in ['home', 'away']) {
      final players = data[side];

      children.add(
        Padding(
          padding: const EdgeInsets.only(top: 10, bottom: 5),
          child: Text(
            side == 'home' ? 'EQUIPO LOCAL' : 'EQUIPO VISITANTE',
            style: const TextStyle(
              fontWeight: FontWeight.bold,
              color: Color(0xFFD6AD60),
              letterSpacing: 1,
            ),
          ),
        ),
      );

      if (players is! List || players.isEmpty) {
        children.add(
          _valueRow('Jugadores', 'Sin registros disponibles'),
        );
        continue;
      }

      for (final player in players) {
        if (player is! Map) {
          continue;
        }

        final name = player['player_name']?.toString() ??
            'Jugador sin nombre';
        final status = player['status']?.toString() ??
            'unknown';
        final markets = player['markets'];

        final playerChildren = <Widget>[
          _valueRow('Estado general', _formatLabel(status), bold: true),
        ];

        if (player['reason'] != null) {
          playerChildren.add(
            _valueRow('Motivo', player['reason']),
          );
        }

        if (player['expected_minutes'] != null) {
          playerChildren.add(
            _valueRow(
              'Minutos esperados',
              player['expected_minutes'],
              bold: true,
            ),
          );
        }

        if (player['expected_minutes_source'] != null) {
          playerChildren.add(
            _valueRow(
              'Fuente de minutos',
              _formatLabel(
                player['expected_minutes_source'].toString(),
              ),
            ),
          );
        }

        if (player['expected_minutes_matches_used'] != null) {
          playerChildren.add(
            _valueRow(
              'Partidos usados para minutos',
              player['expected_minutes_matches_used'],
            ),
          );
        }

        if (player['evidence'] != null) {
          playerChildren.add(
            _renderData(
              player['evidence'],
              label: 'Evidencia del historial',
            ),
          );
        }

        playerChildren.add(const Divider(height: 22));

        if (markets is Map) {
          playerChildren.add(
            _playerShotMarketCard(
              'TIROS TOTALES',
              markets['total_shots'],
            ),
          );

          playerChildren.add(
            _playerShotMarketCard(
              'TIROS A PUERTA',
              markets['shots_on_target'],
            ),
          );
        } else {
          playerChildren.add(
            const Text(
              'No hay mercados calculables para este jugador.',
              style: TextStyle(color: Colors.grey),
            ),
          );
        }

        children.add(
          Card(
            margin: const EdgeInsets.symmetric(vertical: 6),
            child: Padding(
              padding: const EdgeInsets.all(13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    name,
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  if (player['player_id'] != null)
                    _valueRow('ID', player['player_id']),
                  ...playerChildren,
                ],
              ),
            ),
          ),
        );
      }
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: children,
    );
  }

  Widget _playerShotMarketCard(String title, dynamic market) {
    if (market is! Map) {
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 7),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: const TextStyle(
                fontWeight: FontWeight.bold,
                color: Color(0xFFD6AD60),
              ),
            ),
            const SizedBox(height: 5),
            const Text(
              'Sin datos suficientes para calcular este mercado.',
              style: TextStyle(color: Colors.grey),
            ),
          ],
        ),
      );
    }

    final status = market['status']?.toString() ?? 'unknown';
    final probabilities = market['probabilities'];
    final evidence = market['evidence'];

    return Padding(
      padding: const EdgeInsets.only(top: 7, bottom: 9),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: const TextStyle(
              fontWeight: FontWeight.bold,
              color: Color(0xFFD6AD60),
            ),
          ),
          _valueRow('Estado', _formatLabel(status), bold: true),
          if (probabilities is Map) ...[
            const SizedBox(height: 4),
            for (final threshold in ['1+', '2+', '3+'])
              if (probabilities.containsKey(threshold))
                probability(
                  'Probabilidad ${threshold}',
                  probabilities[threshold],
                ),
          ] else
            const Text(
              'Probabilidades no disponibles.',
              style: TextStyle(color: Colors.grey),
            ),
          if (evidence != null)
            _renderData(
              evidence,
              label: 'Evidencia del mercado',
            ),
          const Divider(height: 18),
        ],
      ),
    );
  }

  Widget _formationsSection(dynamic analysis) {
    final tactics = analysis is Map ? analysis['tactics'] : null;

    if (tactics is! Map) {
      return _dataCard(
        'Formaciones',
        {
          'status': 'unavailable',
          'reason': 'No hay información táctica disponible.',
        },
      );
    }

    return _dataCard(
      'Formaciones registradas',
      {
        'local': tactics['home_formation'] ?? 'Sin datos',
        'visitante': tactics['away_formation'] ?? 'Sin datos',
      },
    );
  }

  Widget _overUnderSection(dynamic data) {
    final children = <Widget>[];

    if (data is Map && data.isNotEmpty) {
      for (final entry in data.entries) {
        final line = entry.value;

        children.add(
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Línea ${entry.key} goles',
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
                if (line is Map) ...[
                  _validProbabilityRow('Más de ${entry.key}', line['over']),
                  _validProbabilityRow('Menos de ${entry.key}', line['under']),
                ] else ...[
                  _valueRow('Más de ${entry.key}', 'Sin datos'),
                  _valueRow('Menos de ${entry.key}', 'Sin datos'),
                ],
              ],
            ),
          ),
        );
      }
    }

    if (children.isEmpty) {
      children.add(_valueRow('Mercado', 'Sin datos disponibles'));
    }

    return Card(
      margin: const EdgeInsets.symmetric(vertical: 7),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Más/Menos goles',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold),
            ),
            const Divider(),
            ...children,
          ],
        ),
      ),
    );
  }

  Widget _bothTeamsScoreSection(dynamic data) {
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 7),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Ambos equipos anotan',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold),
            ),
            const Divider(),
            if (data is Map) ...[
              _validProbabilityRow('Sí', data['yes']),
              _validProbabilityRow('No', data['no']),
            ] else ...[
              _valueRow('Sí', 'Sin datos'),
              _valueRow('No', 'Sin datos'),
            ],
          ],
        ),
      ),
    );
  }

  Widget _validProbabilityRow(String label, dynamic value) {
    if (value is num &&
        value.isFinite &&
        value >= 0 &&
        value <= 1) {
      return probability(label, value);
    }

    return _valueRow(label, 'Sin datos');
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

          if (isEspnMatch)
            Card(
              color: Colors.orange.withValues(alpha: 0.12),
              child: const Padding(
                padding: EdgeInsets.all(14),
                child: Text(
                  'PARTIDO DEL CALENDARIO ESPN\n\n'
                  'Este encuentro procede de ESPN. Sus identificadores '
                  'no son compatibles con API-Football. El análisis '
                  'predictivo estará disponible cuando integremos y '
                  'verifiquemos sus estadísticas históricas. '
                  'No se generarán predicciones con datos inventados.',
                  style: TextStyle(color: Colors.orangeAccent),
                ),
              ),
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
            onPressed: (loading || isEspnMatch) ? null : analyze,
            icon: loading
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.analytics),
            label: Text(
              loading
                  ? 'ANALIZANDO...'
                  : (isEspnMatch
                      ? 'ANÁLISIS NO DISPONIBLE'
                      : 'ANALIZAR PARTIDO'),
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

            _sectionTitle('Mercados de goles'),
            _overUnderSection(result!['over_under']),
            _bothTeamsScoreSection(result!['both_teams_score']),

            _sectionTitle('Mercados colectivos por equipo'),
            _dataCard(
              'Tarjetas, córners y tiros',
              result!['team_markets'],
            ),

            _sectionTitle('Mercados individuales de jugadores'),
            _playerShotsSection(result!['player_shots_markets']),

            _sectionTitle('Formaciones oficiales'),
            _formationsSection(result!['analysis']),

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
