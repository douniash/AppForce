import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/main.dart';

void main() {
  test('screen source uses the bookings path', () {
    final source = File('lib/main.dart').readAsStringSync();
    expect(source, contains('/bookings'));
    expect(bookingsPath, '/bookings');
  });
}
