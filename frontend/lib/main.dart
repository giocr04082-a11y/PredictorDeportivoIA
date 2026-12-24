import 'dart:convert';
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const String backendBaseUrl = String.fromEnvironment('BACKEND_BASE_URL', defaultValue: '');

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
      home: const LoginScreen(),
    );
  }
}



class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _username = TextEditingController();
  final _password = TextEditingController();
  bool _loading = false;
  bool _obscurePassword = true;
  String? _error;

  @override
  void dispose() {
    _username.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    final base = backendBaseUrl.trim().replaceFirst(RegExp(r'/+$'), '');

    if (!base.startsWith('https://')) {
      setState(() {
        _error = 'El servidor HTTPS aún no está configurado.';
      });
      return;
    }

    if (_username.text.trim().isEmpty || _password.text.isEmpty) {
      setState(() => _error = 'Escribe tu usuario y contraseña.');
      return;
    }

    FocusScope.of(context).unfocus();
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final response = await http.post(
        Uri.parse('$base/api/v1/auth/login'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({
          'username': _username.text.trim(),
          'password': _password.text,
        }),
      ).timeout(const Duration(seconds: 30));

      final data = jsonDecode(response.body);
      if (response.statusCode != 200) {
        final detail = data is Map ? data['detail'] : null;
        throw Exception(detail?.toString() ?? 'No se pudo iniciar sesión.');
      }

      if (data is! Map || data['access_token'] is! String) {
        throw Exception('El servidor no devolvió un token válido.');
      }

      final token = data['access_token'] as String;
      if (!mounted) return;

      _password.clear();
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(
          builder: (_) => AppShell(accessToken: token),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(
                      Icons.insights,
                      size: 64,
                      color: Color(0xFFD6AD60),
                    ),
                    const SizedBox(height: 16),
                    const Text(
                      'PREDICTOR DEPORTIVO IA',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 21,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 8),
                    const Text('Inicia sesión para continuar'),
                    const SizedBox(height: 24),
                    TextField(
                      controller: _username,
                      enabled: !_loading,
                      textInputAction: TextInputAction.next,
                      autocorrect: false,
                      decoration: const InputDecoration(
                        labelText: 'Usuario',
                        prefixIcon: Icon(Icons.person),
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 16),
                    TextField(
                      controller: _password,
                      enabled: !_loading,
                      obscureText: _obscurePassword,
                      onSubmitted: (_) => _login(),
                      decoration: InputDecoration(
                        labelText: 'Contraseña',
                        prefixIcon: const Icon(Icons.lock),
                        border: const OutlineInputBorder(),
                        suffixIcon: IconButton(
                          onPressed: () => setState(
                            () => _obscurePassword = !_obscurePassword,
                          ),
                          icon: Icon(
                            _obscurePassword
                                ? Icons.visibility
                                : Icons.visibility_off,
                          ),
                        ),
                      ),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 16),
                      Text(
                        _error!,
                        style: const TextStyle(color: Colors.redAccent),
                        textAlign: TextAlign.center,
                      ),
                    ],
                    const SizedBox(height: 24),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: _loading ? null : _login,
                        child: _loading
                            ? const SizedBox(
                                width: 20,
                                height: 20,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Text('INICIAR SESIÓN'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class AppShell extends StatefulWidget {
  final String accessToken;
  const AppShell({super.key, required this.accessToken});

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

  void _returnToLogin() {
    if (!mounted) return;
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const LoginScreen()),
      (route) => false,
    );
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
      final response = await http.get(
        uri,
        headers: {'Authorization': 'Bearer ${widget.accessToken}'},
      ).timeout(
        const Duration(seconds: 30),
      );

      if (response.statusCode == 401) {
        _returnToLogin();
        return;
      }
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
        builder: (_) => FootballScreen(
          match: match,
          accessToken: widget.accessToken,
        ),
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
          const Card(
            color: Color(0xFF172B45),
            child: Padding(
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
  final String accessToken;

  const FootballScreen({
    super.key,
    this.match,
    required this.accessToken,
  });

  @override
  State<FootballScreen> createState() => _FootballScreenState();
}

class _FootballScreenState extends State<FootballScreen> {
  bool loading = false;
  String? error;
  Map<String, dynamic>? result;

  @override
  void initState() {
    super.initState();
    if (widget.match != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) analyze();
      });
    }
  }

  Future<void> analyze() async {
    final match = widget.match;
    if (match == null) {
      setState(() {
        error = 'Selecciona un partido de la lista para iniciar el análisis.';
      });
      return;
    }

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

    final eventId = int.tryParse(fixture['id']?.toString() ?? '');
    final homeId = int.tryParse(home['id']?.toString() ?? '');
    final awayId = int.tryParse(away['id']?.toString() ?? '');
    final leagueSlug = league['slug']?.toString() ?? '';
    if (eventId == null || homeId == null || awayId == null || leagueSlug.isEmpty) {
      setState(() {
        error = 'ESPN no proporcionó identificadores verificables para este partido.';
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
      final response = await http.post(
        Uri.parse('$backendBaseUrl/api/v1/football/predict/espn'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ${widget.accessToken}',
        },
        body: jsonEncode({
          'league_slug': leagueSlug,
          'event_id': eventId,
          'home_team_id': homeId,
          'away_team_id': awayId,
        }),
      ).timeout(const Duration(seconds: 120));

      if (response.statusCode == 401) {
        if (mounted) {
          Navigator.of(context).pushAndRemoveUntil(
            MaterialPageRoute(builder: (_) => const LoginScreen()),
            (route) => false,
          );
        }
        return;
      }

      final decoded = jsonDecode(response.body);
      if (response.statusCode != 200) {
        var message = 'Error ${response.statusCode}';
        if (decoded is Map && decoded['detail'] != null) {
          final detail = decoded['detail'];
          message = detail is Map
              ? (detail['message'] ?? detail.toString()).toString()
              : detail.toString();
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
      if (mounted) setState(() => loading = false);
    }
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



    final homePlayers = data['home'];
    final awayPlayers = data['away'];

    final noHomePlayers =
        homePlayers is! List || homePlayers.isEmpty;
    final noAwayPlayers =
        awayPlayers is! List || awayPlayers.isEmpty;

    if (noHomePlayers && noAwayPlayers) {
      return _dataCard(
        'Mercados individuales',
        {
          'estado': data['status'] ?? 'unavailable',
          'motivo': data['reason'] ??
              'No hay historial individual verificado suficiente.',
        },
      );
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
                  'Probabilidad $threshold',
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

          if (widget.match != null) ...[
            _sectionTitle(
              '${(widget.match!['teams']?['home']?['name'] ?? 'Local')} vs ${(widget.match!['teams']?['away']?['name'] ?? 'Visitante')}',
            ),
            _valueRow('Competición', widget.match!['league']?['name'] ?? 'ESPN'),
            _valueRow('Fuente', 'ESPN'),
          ] else ...[
            const Text(
              'Abre el análisis tocando un partido de la lista.',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.white70),
            ),
          ],
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: (loading || widget.match == null) ? null : analyze,
            icon: loading
                ? const SizedBox(
                    width: 18, height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.refresh),
            label: Text(loading ? 'ANALIZANDO...' : 'ACTUALIZAR ANÁLISIS'),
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
