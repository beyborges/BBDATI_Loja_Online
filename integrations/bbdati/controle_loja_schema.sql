CREATE TABLE IF NOT EXISTS controle_lojas (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  licenca_id INT NOT NULL,
  slug VARCHAR(40) NOT NULL,
  activation_hash CHAR(64) NOT NULL,
  activated_at DATETIME NULL,
  criado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  atualizado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_controle_lojas_licenca (licenca_id),
  UNIQUE KEY uq_controle_lojas_slug (slug),
  CONSTRAINT fk_controle_lojas_licenca FOREIGN KEY (licenca_id) REFERENCES controle_licencas(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
