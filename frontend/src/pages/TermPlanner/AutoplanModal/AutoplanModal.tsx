import React, { useEffect, useMemo, useState } from 'react';
import { ThunderboltFilled } from '@ant-design/icons';
import { message, Modal, Select, Typography } from 'antd';
import { isAxiosError } from 'axios';
import { badCourses } from 'types/userResponse';
import { useAutoplanCoursesMutation, useUserCourses, useUserPlanner } from 'utils/apiHooks/user';
import openNotification from 'utils/openNotification';
import S from './styles';

type Props = {
  open: boolean;
  onCancel: () => void;
};

type APIErrorPayload = {
  detail?: string;
};

const FALLBACK_ERROR = 'No feasible plan was found for the selected courses and constraints.';

const AutoplanModal = ({ open, onCancel }: Props) => {
  const planner = useUserPlanner().data;
  const courses = useUserCourses().data ?? badCourses;
  const autoplanMutation = useAutoplanCoursesMutation();

  const [selectedEndTerm, setSelectedEndTerm] = useState<string>('');

  const unplanned = planner?.unplanned ?? [];
  const unplannedUoc = unplanned.reduce((sum, code) => sum + (courses[code]?.uoc ?? 0), 0);

  const endTermOptions = useMemo(() => {
    if (!planner) {
      return [];
    }

    // Summer can't hold courses while it's turned off, so don't offer it as an end term.
    const terms = planner.isSummerEnabled ? [0, 1, 2, 3] : [1, 2, 3];
    return planner.years.map((_, rowIndex) => {
      const year = planner.startYear + rowIndex;
      return {
        label: String(year),
        options: terms.map((term) => ({
          value: `${year}-${term}`,
          label: `${year} ${term === 0 ? 'Summer' : `T${term}`}`
        }))
      };
    });
  }, [planner]);

  useEffect(() => {
    if (!open || !planner) {
      return;
    }

    const lastYear = planner.startYear + planner.years.length - 1;
    setSelectedEndTerm(`${lastYear}-3`);
  }, [open, planner]);

  const handleSubmit = () => {
    if (!planner || planner.unplanned.length === 0) {
      message.error(
        'All courses are currently planned. Unplan one or more courses first to use Autoplan.'
      );
      return;
    }

    const [endYear, endTerm] = selectedEndTerm.split('-').map(Number);
    if (Number.isNaN(endYear) || Number.isNaN(endTerm) || endTerm === undefined) {
      message.error('Select an end term for autoplan.');
      return;
    }

    autoplanMutation.mutate(
      {
        endTime: [endYear, endTerm]
      },
      {
        onSuccess: () => {
          openNotification({
            type: 'success',
            message: 'Autoplan complete',
            description: (
              <S.NotificationSpan>
                Your planner has been updated. You can keep dragging courses to fit your needs, or
                run Autoplan again with an earlier end term.
              </S.NotificationSpan>
            )
          });
          onCancel();
        },
        onError: (error) => {
          const detail = isAxiosError<APIErrorPayload>(error)
            ? (error.response?.data?.detail ?? FALLBACK_ERROR)
            : FALLBACK_ERROR;

          openNotification({
            type: 'error',
            message: 'Could not generate a plan',
            description: <S.NotificationSpan>{detail}</S.NotificationSpan>
          });
        }
      }
    );
  };

  return (
    <Modal
      title={
        <S.Title>
          <S.TitleIcon>
            <ThunderboltFilled />
          </S.TitleIcon>
          Autoplan
        </S.Title>
      }
      open={open}
      onCancel={onCancel}
      onOk={handleSubmit}
      okText="Generate plan"
      okButtonProps={{ icon: <ThunderboltFilled />, disabled: unplanned.length === 0 }}
      confirmLoading={autoplanMutation.isPending}
      destroyOnHidden
    >
      <S.Body>
        <Typography.Text type="secondary">
          Places your unplanned courses into terms, following prerequisites, term offerings and each
          term&apos;s UOC limit. Courses already in your planner stay where they are.
        </Typography.Text>

        <S.Section>
          <S.SectionHeader>
            <S.SectionTitle>
              {unplanned.length} {unplanned.length === 1 ? 'course' : 'courses'} to place
            </S.SectionTitle>
            <S.UocBadge>{unplannedUoc} UOC</S.UocBadge>
          </S.SectionHeader>
          <S.CourseList>
            {unplanned.map((code) => (
              <S.CourseChip key={code}>{code}</S.CourseChip>
            ))}
          </S.CourseList>
        </S.Section>

        <S.Section>
          <S.SectionTitle>Plan up to</S.SectionTitle>
          <Select
            value={selectedEndTerm || undefined}
            placeholder="Select end term"
            onChange={(value) => setSelectedEndTerm(value)}
            options={endTermOptions}
            style={{ width: '100%' }}
          />
          {planner && !planner.isSummerEnabled && (
            <S.Hint type="secondary">
              Summer term is off. Turn it on in Settings to let Autoplan use it.
            </S.Hint>
          )}
        </S.Section>
      </S.Body>
    </Modal>
  );
};

export default AutoplanModal;
