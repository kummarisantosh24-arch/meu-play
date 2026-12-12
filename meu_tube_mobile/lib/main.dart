import 'package:flutter/material.dart';

void main() {
  runApp(const MeuPlayApp());
}

class MeuPlayApp extends StatelessWidget {
  const MeuPlayApp({super.key});

  @override
  Widget build(BuildContext context) {
    const brandRed = Color(0xFFE82D43);
    return MaterialApp(
      title: 'Meu Play',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(
          seedColor: brandRed,
          brightness: Brightness.dark,
        ),
        scaffoldBackgroundColor: const Color(0xFF101115),
        useMaterial3: true,
      ),
      home: const MeuPlayShell(),
    );
  }
}

class MeuPlayShell extends StatefulWidget {
  const MeuPlayShell({super.key});

  @override
  State<MeuPlayShell> createState() => _MeuPlayShellState();
}

class _MeuPlayShellState extends State<MeuPlayShell> {
  static const _destinations = <NavigationDestination>[
    NavigationDestination(
      key: ValueKey('navigation-home'),
      icon: Icon(Icons.home_outlined),
      selectedIcon: Icon(Icons.home),
      label: 'Home',
    ),
    NavigationDestination(
      key: ValueKey('navigation-shorts'),
      icon: Icon(Icons.smart_display_outlined),
      selectedIcon: Icon(Icons.smart_display),
      label: 'Shorts',
    ),
    NavigationDestination(
      key: ValueKey('navigation-create'),
      icon: Icon(Icons.add_circle_outline),
      selectedIcon: Icon(Icons.add_circle),
      label: 'Create',
    ),
    NavigationDestination(
      key: ValueKey('navigation-subscriptions'),
      icon: Icon(Icons.subscriptions_outlined),
      selectedIcon: Icon(Icons.subscriptions),
      label: 'Subscriptions',
    ),
    NavigationDestination(
      key: ValueKey('navigation-you'),
      icon: Icon(Icons.account_circle_outlined),
      selectedIcon: Icon(Icons.account_circle),
      label: 'You',
    ),
  ];

  static const _pages = <_MeuPlayPage>[
    _MeuPlayPage(
      title: 'Welcome to Meu Play',
      description:
          'Discover videos from the Meu Play community. Connect this Flutter app to your Flask server to load its live video feed.',
      icon: Icons.play_circle_outline,
    ),
    _MeuPlayPage(
      title: 'Shorts',
      description:
          'Vertical Shorts playback is available on the Flask web app. A native playback API is not connected yet.',
      icon: Icons.smart_display_outlined,
    ),
    _MeuPlayPage(
      title: 'Create',
      description:
          'Video uploads use Meu Play’s existing storage and moderation workflow on the web app. Native upload is not connected yet.',
      icon: Icons.add_circle_outline,
    ),
    _MeuPlayPage(
      title: 'Subscriptions',
      description:
          'Subscribed-channel feeds are not available in the current Flask API.',
      icon: Icons.subscriptions_outlined,
    ),
    _MeuPlayPage(
      title: 'You',
      description:
          'Manage your Meu Play profile and account settings on the web app. Native account sign-in is not connected yet.',
      icon: Icons.account_circle_outlined,
    ),
  ];

  int _selectedIndex = 0;

  void _selectPage(int index) {
    setState(() => _selectedIndex = index);
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final isWide = constraints.maxWidth >= 800;
        return Scaffold(
          appBar: AppBar(
            titleSpacing: 20,
            title: const Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.play_circle_fill, color: Color(0xFFFF5261)),
                SizedBox(width: 9),
                Text(
                  'MEU PLAY',
                  style: TextStyle(fontWeight: FontWeight.w800, letterSpacing: 1),
                ),
                SizedBox(width: 8),
                Text(
                  'SK VIDEOS',
                  style: TextStyle(
                    color: Color(0xFFB7BAC3),
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 0.6,
                  ),
                ),
              ],
            ),
          ),
          body: Row(
            children: [
              if (isWide)
                NavigationRail(
                  selectedIndex: _selectedIndex,
                  onDestinationSelected: _selectPage,
                  labelType: NavigationRailLabelType.all,
                  destinations: const [
                    NavigationRailDestination(
                      icon: Icon(Icons.home_outlined),
                      selectedIcon: Icon(Icons.home),
                      label: Text('Home'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.smart_display_outlined),
                      selectedIcon: Icon(Icons.smart_display),
                      label: Text('Shorts'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.add_circle_outline),
                      selectedIcon: Icon(Icons.add_circle),
                      label: Text('Create'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.subscriptions_outlined),
                      selectedIcon: Icon(Icons.subscriptions),
                      label: Text('Subscriptions'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.account_circle_outlined),
                      selectedIcon: Icon(Icons.account_circle),
                      label: Text('You'),
                    ),
                  ],
                ),
              Expanded(
                child: IndexedStack(
                  index: _selectedIndex,
                  children: _pages,
                ),
              ),
            ],
          ),
          bottomNavigationBar: isWide
              ? null
              : NavigationBar(
                  selectedIndex: _selectedIndex,
                  onDestinationSelected: _selectPage,
                  destinations: _destinations,
                ),
        );
      },
    );
  }
}

class _MeuPlayPage extends StatelessWidget {
  const _MeuPlayPage({
    required this.title,
    required this.description,
    required this.icon,
  });

  final String title;
  final String description;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 620),
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Card(
            color: const Color(0xFF191B21),
            child: Padding(
              padding: const EdgeInsets.all(28),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 48, color: theme.colorScheme.primary),
                  const SizedBox(height: 18),
                  Text(
                    title,
                    textAlign: TextAlign.center,
                    style: theme.textTheme.headlineSmall?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    description,
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodyLarge?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                      height: 1.5,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
