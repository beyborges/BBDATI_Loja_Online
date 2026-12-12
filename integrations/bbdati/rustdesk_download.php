<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

function reply(int $status, string $message): void {
    http_response_code($status);
    echo json_encode(['mensagem' => $message], JSON_UNESCAPED_UNICODE);
    exit;
}

function config(): array {
    $data = json_decode((string) @file_get_contents('/etc/bbdati-rustdesk-download.json'), true);
    if (!is_array($data) || empty($data['password_hash']) || empty($data['file']) || empty($data['sha256'])) {
        reply(503, 'Download temporariamente indisponível.');
    }
    return $data;
}

function checkPassword(string $password, string $hash): string {
    $ip = (string) ($_SERVER['REMOTE_ADDR'] ?? 'unknown');
    $path = sys_get_temp_dir() . '/bbdati-rustdesk-rate-' . hash('sha256', $ip) . '.json';
    $handle = @fopen($path, 'c+');
    if (!$handle || !flock($handle, LOCK_EX)) reply(503, 'Não foi possível validar a senha.');
    $now = time();
    $attempts = json_decode((string) stream_get_contents($handle), true);
    $attempts = is_array($attempts) ? array_values(array_filter($attempts, fn($t) => is_int($t) && $t > $now - 600)) : [];
    if (count($attempts) >= 5) {
        flock($handle, LOCK_UN);
        fclose($handle);
        return 'blocked';
    }
    $valid = password_verify($password, $hash);
    if (!$valid) $attempts[] = $now;
    else $attempts = [];
    rewind($handle);
    ftruncate($handle, 0);
    fwrite($handle, json_encode($attempts));
    fflush($handle);
    flock($handle, LOCK_UN);
    fclose($handle);
    return $valid ? 'valid' : 'invalid';
}

function ticketPath(string $ticket): string {
    return sys_get_temp_dir() . '/bbdati-rustdesk-ticket-' . hash('sha256', $ticket);
}

function createTicket(): string {
    $ticket = bin2hex(random_bytes(32));
    $path = ticketPath($ticket);
    $handle = @fopen($path, 'x');
    if (!$handle) reply(503, 'Não foi possível preparar o download.');
    chmod($path, 0600);
    fwrite($handle, (string) (time() + 120));
    fclose($handle);
    return $ticket;
}

function consumeTicket(string $ticket): bool {
    if (!preg_match('/^[a-f0-9]{64}$/D', $ticket)) return false;
    $path = ticketPath($ticket);
    $handle = @fopen($path, 'r+');
    if (!$handle || !flock($handle, LOCK_EX)) return false;
    $valid = (int) stream_get_contents($handle) >= time();
    rewind($handle);
    ftruncate($handle, 0);
    unlink($path);
    flock($handle, LOCK_UN);
    fclose($handle);
    return $valid;
}

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$action = (string) ($_GET['action'] ?? '');

if ($method === 'POST' && $action === 'authorize') {
    $body = json_decode((string) file_get_contents('php://input'), true);
    $password = is_array($body) ? $body['password'] ?? null : null;
    if (!is_string($password) || strlen($password) < 1 || strlen($password) > 128) {
        reply(422, 'Informe a senha de download.');
    }
    $result = checkPassword($password, (string) config()['password_hash']);
    if ($result === 'blocked') reply(429, 'Muitas tentativas. Tente novamente em 10 minutos.');
    if ($result !== 'valid') reply(403, 'Senha incorreta.');
    $ticket = createTicket();
    echo json_encode(['downloadUrl' => '/api_remote/rustdesk_download.php?action=download&ticket=' . $ticket], JSON_UNESCAPED_SLASHES);
    exit;
}

if ($method === 'GET' && $action === 'download') {
    $ticket = (string) ($_GET['ticket'] ?? '');
    if (!consumeTicket($ticket)) reply(403, 'Link de download inválido ou expirado.');
    $cfg = config();
    $file = (string) $cfg['file'];
    $filename = (string) ($cfg['filename'] ?? 'RustDesk-Windows.exe');
    if (!is_file($file) || !preg_match('/^[A-Za-z0-9._-]+\.exe$/D', $filename)
        || !hash_equals(strtolower((string) $cfg['sha256']), (string) hash_file('sha256', $file))) {
        reply(503, 'Instalador temporariamente indisponível.');
    }
    header_remove('Content-Type');
    header('Content-Type: application/octet-stream');
    header('Content-Disposition: attachment; filename="' . $filename . '"');
    header('Content-Length: ' . filesize($file));
    readfile($file);
    exit;
}

reply(404, 'Operação não encontrada.');
