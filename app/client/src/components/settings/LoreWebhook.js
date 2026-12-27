import React from 'react'
import { Button, Stack, TextField, Typography } from '@mui/material'
import SendIcon from '@mui/icons-material/Send'
import { ConfigService } from '../../services'

// Where admins hear on Discord that Lore Suggestions wait. Apart from the webhook for new videos,
// because the message shows explanations in full. onChange(url) stages the setting for the Save bar.
const LoreWebhook = ({ url, isValidUrl, onChange, setAlert }) => {
  const [sending, setSending] = React.useState(false)
  const invalid = url !== '' && !isValidUrl(url)

  const sendTest = async () => {
    setSending(true)
    try {
      await ConfigService.testLoreWebhook(url)
      setAlert({ open: true, message: 'Lore test sent!', type: 'success' })
    } catch (err) {
      setAlert({ open: true, message: err.response?.data?.error || 'The test message could not be sent', type: 'error' })
    } finally {
      setSending(false)
    }
  }

  return (
    <Stack spacing={1.5}>
      <TextField
        size="small"
        label="Discord Webhook URL for Lore Suggestions"
        value={url}
        error={invalid}
        helperText={
          invalid
            ? 'Webhook Format should look like: https://discord.com/api/webhooks/12345/fj8903k'
            : 'One message when an agent brings new Lore Suggestions. Leave empty for no message.'
        }
        onChange={(e) => onChange(e.target.value.trim())}
      />
      <Typography variant="caption" color="text.secondary">
        The message shows explanations in full, private facts included. Use a channel that only admins can read.
      </Typography>
      <Button
        variant="outlined"
        startIcon={<SendIcon />}
        onClick={sendTest}
        disabled={!url || sending}
        sx={{
          borderColor: 'rgba(255, 255, 255, 0.23)',
          color: '#fff',
          '&:hover': { borderColor: '#fff', backgroundColor: 'rgba(255, 255, 255, 0.08)' },
        }}
      >
        Test Lore Webhook
      </Button>
    </Stack>
  )
}

export default LoreWebhook
