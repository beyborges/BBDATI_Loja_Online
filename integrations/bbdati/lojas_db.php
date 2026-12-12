<?php
declare(strict_types=1);

function lojaDb(): PDO {
    $file = PHP_SAPI === 'cli'
        ? '/etc/bbdati-loja-runtime-db.json'
        : '/etc/bbdati-loja-admin-db.json';
    $cfg = json_decode((string) @file_get_contents($file), true);
    if (!is_array($cfg) || empty($cfg['user']) || !isset($cfg['password'])) {
        throw new RuntimeException('Configuração do banco de licenças indisponível.');
    }
    return new PDO(
        'mysql:host=127.0.0.1;dbname=bbdati;charset=utf8mb4',
        (string) $cfg['user'], (string) $cfg['password'],
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
         PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
         PDO::ATTR_EMULATE_PREPARES => false]
    );
}
