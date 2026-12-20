import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import '../lib/main.dart';

void main() {
  test('screen source uses the bookings path', () {
    final source = File('lib/main.dart').readAsStringSync();
    expect(source, contains('/bookings'));
    expect(bookingsPath, '/bookings');
  });
}
