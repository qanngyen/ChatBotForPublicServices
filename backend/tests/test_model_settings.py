import config


def test_model_config_process_then_private_colab_then_primary(monkeypatch):
    monkeypatch.setattr(config, '_process_environment', {'EMBEDDING_MODEL':'process-model'})
    monkeypatch.setattr(config, '_colab_settings', {'EMBEDDING_MODEL':'colab-model'})
    monkeypatch.setenv('EMBEDDING_MODEL', 'primary-model')
    assert config.model_setting('EMBEDDING_MODEL') == 'process-model'
    monkeypatch.setattr(config, '_process_environment', {})
    assert config.model_setting('EMBEDDING_MODEL') == 'colab-model'
    monkeypatch.setattr(config, '_colab_settings', {})
    assert config.model_setting('EMBEDDING_MODEL') == 'primary-model'
    monkeypatch.delenv('EMBEDDING_MODEL')
    assert config.model_setting('EMBEDDING_MODEL', 'default') == 'default'
