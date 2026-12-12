-- Permite classificar clientes da Loja Online no painel BBDATI.
ALTER TABLE clientes
    MODIFY COLUMN plano ENUM('basico', 'profissional', 'premium', 'sistema')
    NULL DEFAULT 'basico';
