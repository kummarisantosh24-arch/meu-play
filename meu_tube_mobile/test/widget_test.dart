import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:meu_play_mobile/main.dart';

void main() {
  testWidgets('mobile navigation switches between Meu Play sections', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(const MeuPlayApp());

    expect(find.text('Welcome to Meu Play'), findsOneWidget);
    expect(find.byType(NavigationBar), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('navigation-shorts')));
    await tester.pumpAndSettle();
    expect(find.text('Shorts'), findsWidgets);
    expect(find.textContaining('native playback API'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('navigation-you')));
    await tester.pumpAndSettle();
    expect(find.text('You'), findsWidgets);
    expect(find.textContaining('Native account sign-in'), findsOneWidget);
  });

  testWidgets('wide layout uses a side navigation rail', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(const MeuPlayApp());

    expect(find.byType(NavigationRail), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);
  });
}
