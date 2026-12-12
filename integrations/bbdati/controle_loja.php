<?php
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
require __DIR__ . '/lojas_db.php';

function reply(int $status, array $data): void {
    http_response_code($status);
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

$auth = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
if (!preg_match('/^Bearer\s+(.+)$/i', $auth, $match)) reply(401, ['mensagem' => 'Sessão inválida.']);
$curl = curl_init('http://127.0.0.1:5000/api/admin/usuarios');
curl_setopt_array($curl, [
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_HTTPHEADER => ['Authorization: Bearer ' . $match[1]],
    CURLOPT_CONNECTTIMEOUT => 2, CURLOPT_TIMEOUT => 5,
]);
curl_exec($curl);
$authStatus = curl_getinfo($curl, CURLINFO_HTTP_CODE);
curl_close($curl);
if ($authStatus !== 200) reply(403, ['mensagem' => 'Acesso restrito a administradores.']);

function validDate($value): ?string {
    if (!is_string($value)) return null;
    $date = DateTimeImmutable::createFromFormat('!Y-m-d', $value);
    return $date && $date->format('Y-m-d') === $value ? $value : null;
}

try {
    $db = lojaDb();
    $method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
    if ($method === 'GET') {
        $rows = $db->query('SELECT l.id, l.slug, l.activated_at, cl.id AS licenca_id, cl.cliente_id,
            cl.inicio, cl.vencimento, cl.periodicidade, cl.valor_mensal, cl.status,
            c.nome AS cliente_nome, c.empresa, c.email, c.ativo AS cliente_ativo
            FROM controle_lojas l JOIN controle_licencas cl ON cl.id=l.licenca_id
            JOIN clientes c ON c.id=cl.cliente_id ORDER BY l.id DESC')->fetchAll();
        $today = date('Y-m-d');
        foreach ($rows as &$row) {
            $row['situacao'] = !(bool) $row['cliente_ativo'] || $row['status'] !== 'ativa'
                ? 'suspensa' : ($row['inicio'] > $today ? 'aguardando' : ($row['vencimento'] < $today ? 'vencida' : 'ativa'));
        }
        reply(200, $rows);
    }
    if (!in_array($method, ['POST', 'PUT'], true)) reply(405, ['mensagem' => 'Método não permitido.']);
    $action = (string) ($_GET['action'] ?? '');
    $id = filter_var($_GET['id'] ?? null, FILTER_VALIDATE_INT);
    if ($action === 'new-code') {
        if ($method !== 'POST' || !$id || $id < 1) reply(422, ['mensagem' => 'Loja inválida.']);
        $code = strtoupper(bin2hex(random_bytes(16)));
        $stmt = $db->prepare('UPDATE controle_lojas SET activation_hash=? WHERE id=? AND activated_at IS NULL');
        $stmt->execute([hash('sha256', $code), $id]);
        if ($stmt->rowCount() !== 1) reply(409, ['mensagem' => 'Código disponível somente antes da ativação.']);
        reply(200, ['activation_code' => $code]);
    }
    $data = json_decode((string) file_get_contents('php://input'), true);
    if (!is_array($data)) reply(400, ['mensagem' => 'Dados inválidos.']);
    $start = validDate($data['inicio'] ?? null);
    $end = validDate($data['vencimento'] ?? null);
    if (!$start || !$end || $end < $start) reply(422, ['mensagem' => 'Período inválido.']);
    $period = (string) ($data['periodicidade'] ?? '');
    $status = (string) ($data['status'] ?? '');
    $price = $data['valor_mensal'] ?? null;
    if (!in_array($period, ['mensal', 'anual'], true)
        || !in_array($status, ['ativa', 'suspensa', 'cancelada'], true)
        || !is_numeric($price) || (float) $price < 0 || (float) $price > 9999999999.99) {
        reply(422, ['mensagem' => 'Dados da licença inválidos.']);
    }
    $price = number_format((float) $price, 2, '.', '');
    if ($method === 'PUT') {
        if (!$id || $id < 1) reply(422, ['mensagem' => 'Loja inválida.']);
        $exists = $db->prepare('SELECT 1 FROM controle_lojas WHERE id=?');
        $exists->execute([$id]);
        if (!$exists->fetchColumn()) reply(404, ['mensagem' => 'Loja não encontrada.']);
        $stmt = $db->prepare('UPDATE controle_licencas cl JOIN controle_lojas l ON l.licenca_id=cl.id
            SET cl.inicio=?,cl.vencimento=?,cl.periodicidade=?,cl.valor_mensal=?,cl.status=? WHERE l.id=?');
        $stmt->execute([$start, $end, $period, $price, $status, $id]);
        reply(200, ['id' => $id]);
    }
    $client = filter_var($data['cliente_id'] ?? null, FILTER_VALIDATE_INT);
    $slug = strtolower(trim((string) ($data['slug'] ?? '')));
    $reserved = ['api', 'api_remote', 'area-cliente', 'bbdati', 'delivery', 'delivery-api',
        'downloads', 'agente', 'eventos', 'eventos-api', 'webhotel',
        'loja_online', 'static', 'admin', 'contato', 'servicos', 'sw', 'favicon'];
    if (!$client || $client < 1 || !preg_match('/^[a-z][a-z0-9-]{2,39}$/D', $slug)
        || in_array($slug, $reserved, true) || file_exists(dirname(__DIR__) . '/' . $slug)) {
        reply(422, ['mensagem' => 'Cliente ou endereço da loja inválido.']);
    }
    $stmt = $db->prepare('SELECT ativo FROM clientes WHERE id=?');
    $stmt->execute([$client]);
    if ((int) $stmt->fetchColumn() !== 1) reply(422, ['mensagem' => 'Escolha um cliente ativo.']);
    $db->beginTransaction();
    $db->exec("INSERT INTO controle_sistemas (nome,descricao,ativo) VALUES ('Loja Online','ModaFiscal ERP por cliente',1)
        ON DUPLICATE KEY UPDATE id=LAST_INSERT_ID(id)");
    $systemId = (int) $db->lastInsertId();
    $stmt = $db->prepare('INSERT INTO controle_licencas
        (sistema_id,cliente_id,periodicidade,identificador,quantidade,inicio,vencimento,valor_mensal,status)
        VALUES (?,?,?,?,1,?,?,?,?)');
    $stmt->execute([$systemId, $client, $period, 'Loja Online: ' . $slug, $start, $end, $price, $status]);
    $licenseId = (int) $db->lastInsertId();
    if ((float) $price > 0) {
        $stmt = $db->prepare('INSERT INTO controle_pagamentos
            (licenca_id,competencia,vencimento,valor,status,observacoes) VALUES (?,?,?,? ,?,?)');
        $stmt->execute([$licenseId, substr($start, 0, 7), $start, $price, 'pendente', 'Licença inicial da Loja Online']);
    }
    $code = strtoupper(bin2hex(random_bytes(16)));
    $stmt = $db->prepare('INSERT INTO controle_lojas (licenca_id,slug,activation_hash) VALUES (?,?,?)');
    $stmt->execute([$licenseId, $slug, hash('sha256', $code)]);
    $newId = (int) $db->lastInsertId();
    $db->commit();
    reply(201, ['id' => $newId, 'activation_code' => $code, 'url' => 'https://www.bbdati.com.br/' . $slug . '/']);
} catch (PDOException $error) {
    if (isset($db) && $db->inTransaction()) $db->rollBack();
    if ($error->getCode() === '23000') reply(409, ['mensagem' => 'Endereço da loja já cadastrado.']);
    error_log('controle_loja: ' . $error->getMessage());
    reply(500, ['mensagem' => 'Erro no cadastro da loja.']);
} catch (Throwable $error) {
    if (isset($db) && $db->inTransaction()) $db->rollBack();
    error_log('controle_loja: ' . $error->getMessage());
    reply(503, ['mensagem' => 'Monitor de licenças indisponível.']);
}
