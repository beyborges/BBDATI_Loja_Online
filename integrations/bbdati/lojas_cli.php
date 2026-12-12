<?php
declare(strict_types=1);
if (PHP_SAPI !== 'cli') { http_response_code(404); exit; }
require __DIR__ . '/lojas_db.php';

function output(array $data): void {
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

$data = json_decode((string) file_get_contents('php://stdin'), true);
$slug = (string) ($data['slug'] ?? '');
$action = (string) ($data['action'] ?? '');
if (!preg_match('/^[a-z][a-z0-9-]{2,39}$/D', $slug)
    || !in_array($action, ['status', 'activate', 'release'], true)) output(['found' => false]);

try {
    $db = lojaDb();
    $stmt = $db->prepare('SELECT l.id, l.activation_hash, l.activated_at, cl.inicio, cl.vencimento,
        cl.status, c.nome, c.empresa, c.ativo AS cliente_ativo, s.ativo AS sistema_ativo
        FROM controle_lojas l JOIN controle_licencas cl ON cl.id=l.licenca_id
        JOIN clientes c ON c.id=cl.cliente_id JOIN controle_sistemas s ON s.id=cl.sistema_id
        WHERE l.slug=? AND s.nome=? LIMIT 1');
    $stmt->execute([$slug, 'Loja Online']);
    $row = $stmt->fetch();
    if (!$row) output(['found' => false]);
    $today = date('Y-m-d');
    $active = $row['status'] === 'ativa' && (int) $row['cliente_ativo'] === 1
        && (int) $row['sistema_ativo'] === 1 && $row['inicio'] <= $today
        && $row['vencimento'] >= $today;
    $licenseStatus = !$row['cliente_ativo'] || !$row['sistema_ativo'] || $row['status'] !== 'ativa'
        ? 'suspensa' : ($row['inicio'] > $today ? 'aguardando' : ($row['vencimento'] < $today ? 'vencida' : 'ativa'));
    $company = trim((string) ($row['empresa'] ?: $row['nome']));
    if ($action === 'status') output([
        'found' => true, 'active' => $active, 'activated' => $row['activated_at'] !== null,
        'license_status' => $licenseStatus, 'expires_at' => $row['vencimento'], 'company' => $company,
    ]);
    $code = (string) ($data['code'] ?? '');
    if (!$active || strlen($code) < 16 || !hash_equals($row['activation_hash'], hash('sha256', $code))) {
        output(['ok' => false]);
    }
    if ($action === 'activate') {
        $stmt = $db->prepare('UPDATE controle_lojas SET activated_at=NOW() WHERE id=? AND activated_at IS NULL');
        $stmt->execute([(int) $row['id']]);
        output(['ok' => $stmt->rowCount() === 1, 'company' => $company]);
    }
    $stmt = $db->prepare('UPDATE controle_lojas SET activated_at=NULL WHERE id=? AND activated_at >= NOW() - INTERVAL 5 MINUTE');
    $stmt->execute([(int) $row['id']]);
    output(['ok' => $stmt->rowCount() === 1]);
} catch (Throwable $error) {
    error_log('lojas_cli: ' . $error->getMessage());
    fwrite(STDERR, "Falha no monitor de licenças.\n");
    exit(1);
}
