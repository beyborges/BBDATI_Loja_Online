<?php
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
require __DIR__ . '/lojas_db.php';

function reply(int $status, string $message): void {
    http_response_code($status);
    echo json_encode(['mensagem' => $message], JSON_UNESCAPED_UNICODE);
    exit;
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'DELETE') reply(405, 'Método não permitido.');
$id = filter_var($_GET['id'] ?? null, FILTER_VALIDATE_INT);
if (!$id || $id < 1) reply(422, 'Cliente inválido.');
$auth = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
if (!preg_match('/^Bearer\s+(.+)$/i', $auth, $match)) reply(401, 'Sessão inválida.');

$curl = curl_init('http://127.0.0.1:5000/api/admin/usuarios');
curl_setopt_array($curl, [
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_HTTPHEADER => ['Authorization: Bearer ' . $match[1]],
    CURLOPT_CONNECTTIMEOUT => 2,
    CURLOPT_TIMEOUT => 5,
]);
curl_exec($curl);
$authStatus = curl_getinfo($curl, CURLINFO_HTTP_CODE);
curl_close($curl);
if ($authStatus !== 200) reply(403, 'Acesso restrito a administradores.');

try {
    $db = lojaDb();
    $db->beginTransaction();
    $client = $db->prepare('SELECT id, email FROM clientes WHERE id=? FOR UPDATE');
    $client->execute([$id]);
    $row = $client->fetch();
    if (!$row) {
        $db->rollBack();
        reply(404, 'Cliente não encontrado.');
    }
    if (strcasecmp((string) $row['email'], 'admin@bbdati.com.br') === 0) {
        $db->rollBack();
        reply(409, 'O cadastro administrativo principal não pode ser excluído.');
    }
    $linked = $db->prepare('SELECT 1 FROM controle_licencas WHERE cliente_id=? LIMIT 1');
    $linked->execute([$id]);
    if ($linked->fetchColumn()) {
        $db->rollBack();
        reply(409, 'Cliente com licença vinculada. Desative o cadastro em Editar; a licença e o histórico serão preservados.');
    }
    $delete = $db->prepare('DELETE FROM clientes WHERE id=?');
    $delete->execute([$id]);
    $db->commit();
    reply(200, 'Cliente excluído.');
} catch (PDOException $error) {
    if (isset($db) && $db->inTransaction()) $db->rollBack();
    if (($error->errorInfo[0] ?? '') === '23000') {
        reply(409, 'Cliente possui registros vinculados e não pode ser excluído. Desative-o em Editar.');
    }
    error_log('clientes_delete: ' . $error->getMessage());
    reply(500, 'Não foi possível excluir o cliente.');
} catch (Throwable $error) {
    if (isset($db) && $db->inTransaction()) $db->rollBack();
    error_log('clientes_delete: ' . $error->getMessage());
    reply(500, 'Não foi possível excluir o cliente.');
}
