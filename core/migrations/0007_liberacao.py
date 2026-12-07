import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0006_turma_perfilusuario_turma'),
    ]

    operations = [
        migrations.CreateModel(
            name='Liberacao',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('data', models.DateField()),
                ('quiz', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='liberacoes', to='core.quiz')),
                ('turma', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='liberacoes', to='core.turma')),
            ],
            options={
                'verbose_name': 'liberação',
                'verbose_name_plural': 'liberações',
                'ordering': ['data', 'quiz__fase__numero', '-quiz__tipo'],
            },
        ),
        migrations.AddConstraint(
            model_name='liberacao',
            constraint=models.UniqueConstraint(fields=('turma', 'quiz'), name='um_quiz_liberado_uma_vez_por_turma'),
        ),
    ]
