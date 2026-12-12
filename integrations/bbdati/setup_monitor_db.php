<?php
// Run once as root from the server shell. The private JSON input is deleted after setup.
declare(strict_types=1);
if (PHP_SAPI !== 'cli' || posix_geteuid() !== 0) exit(1);
$cfg = json_decode((string) file_get_contents($argv[1] ?? ''), true);
if (!is_array($cfg)) throw new RuntimeException('Private input missing.');
$db = new PDO('mysql:host=127.0.0.1;dbname=bbdati;charset=utf8mb4',
    $cfg['root_user'], $cfg['root_password'], [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
$db->exec((string) file_get_contents(__DIR__ . '/controle_loja_schema.sql'));
$db->exec((string) file_get_contents(__DIR__ . '/client_plan_sistema.sql'));

foreach ([
    'bbdati_loja_admin' => $cfg['admin_password'],
    'bbdati_loja_runtime' => $cfg['runtime_password'],
] as $user => $password) {
    foreach (['127.0.0.1', 'localhost'] as $host) {
        $identity = "'" . $user . "'@'" . $host . "'";
        $quoted = $db->quote($password);
        $db->exec("CREATE USER IF NOT EXISTS $identity IDENTIFIED BY $quoted");
        $db->exec("ALTER USER $identity IDENTIFIED BY $quoted");
        $grants = $user === 'bbdati_loja_admin'
            ? [
                'clientes' => 'SELECT,DELETE',
                'controle_sistemas' => 'SELECT,INSERT,UPDATE',
                'controle_licencas' => 'SELECT,INSERT,UPDATE',
                'controle_pagamentos' => 'SELECT,INSERT',
                'controle_lojas' => 'SELECT,INSERT,UPDATE',
            ]
            : [
                'clientes' => 'SELECT',
                'controle_sistemas' => 'SELECT',
                'controle_licencas' => 'SELECT',
                'controle_lojas' => 'SELECT,UPDATE',
            ];
        foreach ($grants as $table => $privileges) {
            $db->exec("GRANT $privileges ON bbdati.$table TO $identity");
        }
    }
}

foreach ([
    '/etc/bbdati-loja-admin-db.json' => ['bbdati_loja_admin', $cfg['admin_password'], 'daemon'],
    '/etc/bbdati-loja-runtime-db.json' => ['bbdati_loja_runtime', $cfg['runtime_password'], 'modafiscal'],
] as $file => [$user, $password, $group]) {
    file_put_contents($file, json_encode(['user' => $user, 'password' => $password], JSON_UNESCAPED_SLASHES));
    chown($file, 'root');
    chgrp($file, $group);
    chmod($file, 0640);
}
echo "Loja monitor schema and restricted database users ready.\n";
